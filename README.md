# GarantiaIA

**Extração de dados de propostas de Seguro Garantia Judicial com LLMs, cotação via API e avaliação comparativa de modelos.**

[![CI](https://github.com/yDiegoRosa/GarantiaIA/actions/workflows/ci.yml/badge.svg)](https://github.com/yDiegoRosa/GarantiaIA/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Status](https://img.shields.io/badge/status-em%20desenvolvimento-orange)
![Licença](https://img.shields.io/badge/licença-MIT-blue)

> **Projeto de estudo.** Foi inspirado em informações públicas sobre como o mercado segurador usa IA para agilizar cotações. Não tem relação com sistemas, produtos ou dados de nenhuma seguradora. Todos os documentos usados aqui são **sintéticos**, gerados por script, e os valores de taxa e prêmio são **fictícios**.

---

## Demonstração

| | |
|---|---|
| Aplicação online | _link do deploy (Streamlit Cloud ou Hugging Face Spaces)_ |
| Vídeo / GIF | _adicionar após o deploy_ |

---

## O problema

Em operações de seguro, boa parte do tempo vai para ler propostas e contratos e redigitar os dados em sistemas de cotação. Esse trabalho é repetitivo, sujeito a erro e fácil de automatizar com modelos de linguagem, **desde que a qualidade seja medida** e que a decisão final continue com uma pessoa.

Este projeto implementa um fluxo pequeno e completo desse tipo de automação e, principalmente, **mede quão bem ele funciona**.

## O que o projeto faz

1. Recebe uma proposta de Seguro Garantia Judicial em **PDF ou texto**.
2. Envia o conteúdo a um **LLM** com um prompt versionado e pede uma saída em **JSON estruturado**.
3. **Valida** o resultado com Pydantic (tipos, formatos, campos obrigatórios).
4. Calcula uma **cotação ilustrativa** com uma regra simples e configurável.
5. Expõe tudo por uma **API (FastAPI)** e uma **interface web**.
6. Roda um **script de avaliação** que compara modelos e versões de prompt contra um gabarito e gera uma tabela de resultados.

```
Proposta (PDF/texto)
        │
        ▼
 Pré-processamento ──► Prompt versionado ──► LLM (Claude / OpenAI / Gemini)
                                                    │
                                                    ▼
                                         JSON estruturado (bruto)
                                                    │
                                                    ▼
                                    Validação (Pydantic) ──► erros e campos faltantes
                                                    │
                                                    ▼
                                      Cotação (regra configurável)
                                                    │
                                    ┌───────────────┴───────────────┐
                                    ▼                               ▼
                              API FastAPI                    Interface web
```

## Campos extraídos

| Campo | Tipo | Exemplo |
|---|---|---|
| `tomador_nome` | texto | Empresa Exemplo Ltda. |
| `tomador_documento` | CNPJ (fictício) | 00.000.000/0001-00 |
| `numero_processo` | texto (formato CNJ) | 0000000-00.2025.5.01.0000 |
| `modalidade` | enumeração | depósito recursal trabalhista, judicial tributário, judicial cível |
| `valor_garantia` | decimal (R$) | 150000.00 |
| `vigencia_inicio` | data | 2026-01-15 |
| `vigencia_meses` | inteiro | 12 |
| `tribunal` | texto | TRT-1 |

Campos ausentes ou ambíguos devem voltar como `null` e entrar na lista de pendências, **nunca** ser inventados pelo modelo.

## Stack

- **Linguagem:** Python 3.11+
- **API:** FastAPI + Uvicorn
- **Validação e schemas:** Pydantic
- **LLMs:** Claude, OpenAI e Gemini, com uma camada de abstração para trocar de provedor por configuração
- **Leitura de PDF:** `pypdf` ou `pdfplumber`
- **Interface:** Streamlit (ou Gradio)
- **Avaliação:** scripts em Python, `pandas` para as tabelas
- **Qualidade:** `pytest`, `ruff`
- **Versionamento:** Git/GitHub

## Estrutura do repositório

```
garantia-ia/
├── app/
│   ├── api/                # rotas FastAPI
│   ├── core/               # configuração, logging
│   ├── llm/                # clientes por provedor + interface comum
│   ├── extraction/         # pipeline de extração e validação
│   ├── pricing/            # regra de cotação ilustrativa
│   └── schemas.py          # modelos Pydantic
├── ui/                     # interface web
├── prompts/                # prompts versionados (v1, v2, v3...)
├── data/
│   ├── synthetic/          # propostas sintéticas (PDF/texto)
│   └── gold/               # gabarito (JSON) de cada documento
├── scripts/
│   ├── generate_synthetic.py   # gera propostas e gabaritos
│   └── evaluate.py             # compara modelos e prompts
├── reports/                # resultados das avaliações
├── tests/
├── config/
│   ├── models.yaml         # modelos que serão comparados
│   └── pricing.yaml        # taxas fictícias por modalidade
├── .env.example
├── requirements.txt
└── README.md
```

## Como rodar

### 1. Clonar e instalar

```bash
git clone https://github.com/<seu-usuario>/garantia-ia.git
cd garantia-ia
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configurar as chaves de API

Copie o arquivo de exemplo e preencha **somente** os provedores que for usar:

```bash
cp .env.example .env
```

```env
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
GEMINI_API_KEY=
LLM_PROVIDER=gemini           # gemini | openai (anthropic ainda não implementado)
LLM_MODEL=                    # nome do modelo escolhido
PROMPT_VERSION=v1
```

> Nunca faça commit do `.env`. Ele já está no `.gitignore`.

### 3. Gerar os dados sintéticos

```bash
python scripts/generate_synthetic.py --n 50
```

Cria as propostas em `data/synthetic/` e o gabarito de cada uma em `data/gold/`. A geração tem semente fixa para ser reproduzível.

### 4. Rodar a extração

O provedor padrão é o **Gemini** (`gemini-3.5-flash-lite`), que tem nível gratuito. Crie a chave em [aistudio.google.com/apikey](https://aistudio.google.com/apikey) e preencha `GEMINI_API_KEY` no `.env`. Quando o limite por minuto é atingido, o cliente espera o tempo indicado pela API e continua sozinho.

> No nível gratuito, o Google usa o conteúdo enviado para melhorar seus produtos. Envie apenas os documentos sintéticos, **nunca propostas reais**.

Também há um cliente **OpenAI** (`gpt-6-luna`, chamadas cobradas): defina `OPENAI_API_KEY` e use `--provider openai`.

```bash
# um documento: imprime campos, pendências e meta (modelo, prompt, latência, tokens)
python scripts/extract.py data/synthetic/proposta_001.pdf

# os 50 documentos (baseline)
python scripts/extract.py --todos
```

A rodada completa cria uma pasta em `reports/` com `resultados.jsonl` (um resultado por linha, com a resposta bruta do modelo e o gabarito) e `erros.md` (campos que divergem do gabarito, para conferência manual).

Respostas que não passam na validação são repetidas até 3 vezes; se continuarem inválidas, o documento sai com `erro` preenchido e todos os campos como pendência.

### 5. Subir a API

```bash
uvicorn app.api.main:app --reload
```

Documentação interativa em `http://localhost:8000/docs`.

### 6. Subir a interface

```bash
streamlit run ui/app.py
```

### 7. Rodar os testes

```bash
pytest
```

Os testes usam um LLM simulado e não fazem chamadas reais.

## API

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/health` | Verificação de disponibilidade |
| `POST` | `/extrair` | Recebe uma proposta e devolve os campos extraídos e validados |
| `POST` | `/cotar` | Recebe os campos validados e devolve a cotação ilustrativa |

Exemplo de extração (PDF ou `.txt`; resposta resumida, valores ilustrativos):

```bash
curl -X POST http://localhost:8000/extrair \
  -F "arquivo=@data/synthetic/proposta_001.pdf"
```

```json
{
  "campos": {
    "tomador_nome": "Empresa Exemplo Ltda.",
    "modalidade": "deposito_recursal_trabalhista",
    "valor_garantia": "150000.00",
    "vigencia_meses": 12
  },
  "pendencias": [],
  "meta": {
    "modelo": "…",
    "prompt_versao": "v1",
    "latencia_ms": 0
  }
}
```

O bloco `campos` pode ser enviado direto para a cotação, depois da conferência humana:

```bash
curl -X POST http://localhost:8000/cotar \
  -H "Content-Type: application/json" \
  -d '{"modalidade": "deposito_recursal_trabalhista", "valor_garantia": "150000.00", "vigencia_meses": 12}'
```

```json
{
  "premio": "4500.00",
  "taxa_anual": "0.03",
  "modalidade": "deposito_recursal_trabalhista",
  "valor_garantia": "150000.00",
  "vigencia_meses": 12,
  "aviso": "Cotação ilustrativa, com taxas fictícias. Não use para precificar seguros."
}
```

Os valores em dinheiro vão como texto para não perder precisão. Erros trazem a explicação em `detail`:

| Código | Quando |
|---|---|
| `413` | Arquivo acima de `MAX_UPLOAD_MB` (padrão: 5 MB) ou texto acima de 50 mil caracteres |
| `415` | O arquivo não é PDF nem texto |
| `422` | Arquivo vazio, PDF ilegível ou sem texto, ou dados inválidos em `/cotar` |
| `502` | O provedor de LLM falhou, atingiu o limite por minuto ou não devolveu dados válidos |
| `503` | Provedor de LLM sem chave, sem cota diária ou mal configurado |

## Cotação (ilustrativa)

A cotação usa uma regra deliberadamente simples, só para fechar o fluxo:

```
premio = valor_garantia × taxa_anual(modalidade) × (vigencia_meses / 12)
```

As taxas ficam em `config/pricing.yaml` e são **fictícias**. O objetivo do projeto não é precificar seguro, e sim automatizar a leitura do documento e medir a qualidade dessa leitura.

## Prompts versionados

Cada versão do prompt fica em `prompts/` e tem um registro do que mudou e do efeito medido.

| Versão | Mudança | Efeito observado |
|---|---|---|
| v1 | Instrução básica + schema JSON + regra "usar `null` se não houver o dado" | _a preencher_ |
| v2 | Exemplos (few-shot) | _a preencher_ |
| v3 | Normalização de datas e valores no próprio prompt | _a preencher_ |

## Avaliação

### Metodologia

- **Conjunto:** N propostas sintéticas com gabarito (`data/gold/`).
- **Comparação:** cada combinação de modelo e versão de prompt processa o mesmo conjunto, com a mesma temperatura e a mesma semente quando o provedor permitir.
- **Métricas:**
  - **Acerto por campo:** o valor extraído é igual ao do gabarito (comparação normalizada para datas, valores e documentos).
  - **Acerto por documento:** todos os campos corretos.
  - **JSON válido:** percentual de respostas que passam na validação do Pydantic.
  - **Taxa de alucinação:** campo preenchido quando o gabarito é `null`.
  - **Latência:** mediana e percentil 95.
  - **Custo por documento:** calculado a partir dos tokens usados.

Para reproduzir:

```bash
python scripts/evaluate.py --models config/models.yaml --prompts v1 v2 v3
```

O relatório é salvo em `reports/`.

### Resultados

> Preencher com os números medidos. Não publicar valores estimados.

| Modelo | Prompt | Acerto por campo | Acerto por documento | JSON válido | Alucinação | Latência (p50) | Custo / doc |
|---|---|---|---|---|---|---|---|
| _modelo A_ | v3 | — | — | — | — | — | — |
| _modelo B_ | v3 | — | — | — | — | — | — |
| _modelo C_ | v3 | — | — | — | — | — | — |

**Principais aprendizados:** _a preencher depois da avaliação (por exemplo: quais campos mais erram, qual prompt reduziu mais os erros, qual modelo tem melhor custo-benefício)._

## Uso responsável de dados e de IA

- **Sem dados reais.** Todos os documentos são sintéticos e os CNPJs e números de processo são fictícios. Nenhum dado pessoal ou de cliente é usado, em linha com a LGPD.
- **Humano na decisão.** A saída do modelo é uma sugestão. A interface mostra os campos extraídos e as pendências para conferência antes de qualquer cotação.
- **Sem invenção de dados.** O prompt exige `null` quando a informação não está no documento, e a taxa de alucinação é medida na avaliação.
- **Rastreabilidade.** Cada resposta guarda o modelo, a versão do prompt e a latência, para que qualquer resultado possa ser reproduzido e auditado.
- **Chaves e segredos** ficam apenas em variáveis de ambiente.

## Limitações

- Os documentos sintéticos são mais regulares do que propostas reais. O desempenho em documentos reais, com layouts variados e digitalizações ruins, tende a ser pior.
- Não há OCR para PDFs escaneados na versão atual.
- A cotação é ilustrativa e não deve ser usada para precificar seguros.
- Os resultados dependem dos modelos e versões testados na data da avaliação e podem mudar.

## Roadmap

- [x] Gerador de propostas sintéticas com gabarito
- [x] Extração com saída estruturada e validação
- [x] API FastAPI (`/extrair`, `/cotar`)
- [ ] Interface web
- [ ] Script de avaliação e relatório comparativo
- [ ] Deploy e demonstração em vídeo/GIF
- [ ] **Extra:** perguntas e respostas sobre condições gerais de seguro com RAG (embeddings), citando o trecho usado
- [ ] **Extra:** agente simples com *tool calling*, em que o modelo decide quando chamar a função de cotação
- [ ] **Extra:** OCR para documentos escaneados

## Contribuição

Sugestões e issues são bem-vindas. Para mudanças maiores, abra uma issue antes para discutirmos.

## Licença

Distribuído sob a licença MIT. Veja o arquivo `LICENSE`.

## Autor

**Diego Rosa da Silva**
[LinkedIn](https://www.linkedin.com/in/rdiegosilva)
