# GarantiaIA

**Extração de dados de propostas de Seguro Garantia Judicial com LLMs, cotação via API e avaliação comparativa de modelos.**

[![CI](https://github.com/yDiegoRosa/GarantiaIA/actions/workflows/ci.yml/badge.svg)](https://github.com/yDiegoRosa/GarantiaIA/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%20a%203.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Status](https://img.shields.io/badge/status-em%20desenvolvimento-orange)
![Licença](https://img.shields.io/badge/licença-MIT-blue)

> **Projeto de estudo.** Foi inspirado em informações públicas sobre como o mercado segurador usa IA para agilizar cotações. Não tem relação com sistemas, produtos ou dados de nenhuma seguradora. Todos os documentos usados aqui são **sintéticos**, gerados por script, e os valores de taxa e prêmio são **fictícios**.

---

## Demonstração

Envio da proposta, extração, correção de dois campos e cotação, com um documento sintético e o `gemini-3.5-flash-lite`:

![Demonstração: envio da proposta, extração, correção e cotação](docs/demo.gif)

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

E três extras:

- **Agente:** um pedido em linguagem natural ("quanto fica esta proposta com prazo de 2 anos?") em que o modelo decide, por *tool calling*, quando ler a proposta e quando cotar.
- **Perguntas com citação (RAG):** respostas sobre Seguro Garantia baseadas em normas públicas, com cada citação conferida no documento original.
- **OCR:** propostas escaneadas, sem texto no PDF, são lidas com o Tesseract.

```
Proposta (PDF/texto)
        │
        ▼
 Leitura (ou OCR) ───► Prompt versionado ──► LLM (Claude / OpenAI / Gemini)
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
| `numero_processo` | texto (formato CNJ) | 0000000-74.2025.5.01.0000 |
| `modalidade` | enumeração | depósito recursal trabalhista, judicial tributário, judicial cível |
| `valor_garantia` | decimal (R$) | 150000.00 |
| `vigencia_inicio` | data | 2026-01-15 |
| `vigencia_meses` | inteiro | 12 |
| `tribunal` | texto | TRT-1 |

Campos ausentes ou ambíguos devem voltar como `null` e entrar na lista de pendências, **nunca** ser inventados pelo modelo.

## Stack

- **Linguagem:** Python 3.11 a 3.14
- **API:** FastAPI + Uvicorn
- **Validação e schemas:** Pydantic
- **LLMs:** Claude, OpenAI e Gemini, com uma camada de abstração para trocar de provedor por configuração
- **Leitura de PDF:** `pdfplumber`; para escaneados, `pypdfium2` (imagem da página) e Tesseract via `pytesseract`
- **Perguntas com citação:** embeddings do Gemini e ChromaDB
- **Interface:** Streamlit
- **Avaliação:** scripts em Python, `pandas` para as tabelas
- **Qualidade:** `pytest`, `ruff`
- **Versionamento:** Git/GitHub

## Estrutura do repositório

```
GarantiaIA/
├── app/
│   ├── api/                # rotas FastAPI e limite diário de uso
│   ├── agent/              # agente com tool calling
│   ├── core/               # configuração
│   ├── synthetic/          # gerador de propostas e gabaritos
│   ├── llm/                # clientes por provedor + interface comum
│   ├── extraction/         # leitura (PDF, texto, OCR), extração e validação
│   ├── evaluation/         # comparação com o gabarito, métricas e relatório
│   ├── pricing/            # regra de cotação ilustrativa
│   ├── rag/                # perguntas sobre as normas, com citação
│   └── schemas.py          # modelos Pydantic
├── ui/                     # interface web (Streamlit), que consome a API
├── prompts/                # prompts versionados: extração (v1 a v3), agente e perguntas
├── data/
│   ├── synthetic/          # propostas sintéticas (PDF/texto)
│   ├── gold/               # gabarito (JSON) de cada documento
│   ├── holdout/            # segundo conjunto, só para confirmar os resultados
│   ├── conhecimento/       # normas públicas, trechos e embeddings
│   └── perguntas/          # 10 perguntas com resposta esperada
├── scripts/
│   ├── generate_synthetic.py   # gera propostas e gabaritos
│   ├── extract.py              # extrai os campos de um ou de todos os documentos
│   ├── evaluate.py             # compara modelos e prompts
│   ├── generate_scanned.py     # versões escaneadas das propostas, para medir o OCR
│   ├── index_documents.py      # refaz os trechos e embeddings das normas
│   └── evaluate_questions.py   # mede as respostas com citação
├── reports/                # resultados das avaliações
├── tests/
├── docs/                   # GIF da demonstração
├── .streamlit/             # configuração da interface e modelo de segredos
├── config/
│   ├── models.yaml         # modelos que serão comparados
│   └── pricing.yaml        # taxas fictícias por modalidade
├── .env.example
├── requirements.txt
├── packages.txt            # programas que a hospedagem instala (Tesseract)
└── README.md
```

## Como rodar

### 1. Clonar e instalar

Use Python **3.11, 3.12, 3.13 ou 3.14**. O 3.15 ainda não funciona, porque parte das dependências não tem pacote pronto para ele.

```bash
git clone https://github.com/yDiegoRosa/GarantiaIA.git
cd GarantiaIA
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
LLM_PROVIDER=gemini
PROMPT_VERSION=v3
```

`LLM_PROVIDER` aceita `gemini`, `anthropic` ou `openai`. As outras opções estão comentadas no `.env.example`.

> Nunca faça commit do `.env`. Ele já está no `.gitignore`.

### 3. Gerar os dados sintéticos

```bash
python scripts/generate_synthetic.py --n 50
```

Cria as propostas em `data/synthetic/` e o gabarito de cada uma em `data/gold/`. Esses arquivos já vêm no repositório, e a semente fixa faz o comando gerar sempre os mesmos.

### 4. Rodar a extração

O provedor padrão é o **Gemini** (`gemini-3.5-flash-lite`), que tem nível gratuito. Crie a chave em [aistudio.google.com/apikey](https://aistudio.google.com/apikey) e preencha `GEMINI_API_KEY` no `.env`. Quando o limite por minuto é atingido, o cliente espera o tempo indicado pela API e continua sozinho.

> No nível gratuito, o Google usa o conteúdo enviado para melhorar seus produtos. Envie apenas os documentos sintéticos, **nunca propostas reais**.

Para trocar de provedor, preencha a chave dele e mude `LLM_PROVIDER` (ou use `--provider`). O resto do código não muda. As chamadas à Anthropic e à OpenAI são **cobradas**.

| Provedor | Modelo padrão | Chave |
|---|---|---|
| `gemini` | `gemini-3.5-flash-lite` | `GEMINI_API_KEY` |
| `anthropic` | `claude-haiku-5-5` | `ANTHROPIC_API_KEY` |
| `openai` | `gpt-6-luna` | `OPENAI_API_KEY` |

```bash
# um documento: imprime campos, pendências e meta (modelo, prompt, latência, tokens)
python scripts/extract.py data/synthetic/proposta_001.pdf

# os 50 documentos
python scripts/extract.py --todos
```

A rodada completa cria uma pasta em `reports/` com `resultados.jsonl` (um resultado por linha, com a resposta bruta do modelo e o gabarito) e `erros.md` (campos que divergem do gabarito, para conferência manual).

Respostas que não passam na validação são repetidas até 3 vezes; se continuarem inválidas, o documento sai com `erro` preenchido e todos os campos como pendência.

A validação confere o **dígito verificador** do número do processo (padrão CNJ), o que pega números com formato certo e algum dígito trocado. Se esse for o único problema depois das 3 tentativas, só o processo vira pendência e os outros campos são mantidos.

### 5. Subir a API

```bash
uvicorn app.api.main:app --reload
```

Documentação interativa em `http://localhost:8000/docs`.

### 6. Subir a interface

Com a API no ar, em outro terminal:

```bash
streamlit run ui/app.py
```

A página **Proposta** segue três passos: enviar a proposta, conferir e corrigir os campos (com modelo, versão do prompt e latência à vista) e calcular a cotação. Se um campo for editado depois, a cotação antiga some até ser recalculada. O endereço da API vem de `API_BASE_URL`.

A página **Agente** recebe um pedido em linguagem natural, com ou sem documento, e mostra cada ferramenta que o modelo usou. A página **Perguntas** responde sobre as normas, com a citação e o link do documento. As duas exigem a `GEMINI_API_KEY`.

Para usar só um terminal, defina `API_BASE_URL=embutida` no `.env`: a interface sobe a API no mesmo processo, e o passo 5 não é necessário.

### 7. Ler propostas escaneadas (opcional)

PDFs com texto não precisam disto. Para os escaneados, instale o [Tesseract](https://github.com/tesseract-ocr/tesseract) com o idioma português:

- **Linux (Debian/Ubuntu):** `sudo apt-get install tesseract-ocr tesseract-ocr-por`
- **Windows e macOS:** instale o Tesseract e, se o português não vier junto, baixe o [`por.traineddata`](https://github.com/tesseract-ocr/tessdata_fast/blob/main/por.traineddata) para a pasta `.tessdata/` do projeto.

Sem o Tesseract, o resto funciona e um PDF escaneado recebe uma mensagem de erro clara.

### 8. Rodar os testes

```bash
pytest
```

Os testes usam um LLM simulado e não fazem chamadas reais. O teste que lê uma imagem de verdade é pulado se o Tesseract não estiver instalado.

### 9. Publicar a interface

O projeto está preparado para o [Streamlit Community Cloud](https://share.streamlit.io), que é gratuito e roda um processo só:

1. Entre com a conta do GitHub e crie um app apontando para este repositório, branch `main`, arquivo `ui/app.py`.
2. Em **Advanced settings**, escolha o Python 3.11 e cole em **Secrets** o conteúdo de `.streamlit/secrets.toml.example`, com a sua `GEMINI_API_KEY`.

Proteções contra custo e exposição:

- **Custo:** use uma chave do nível gratuito, em um projeto do Google **sem faturamento ativado**. Se a cota acabar, as chamadas falham em vez de gerar cobrança.
- **Cota:** `LIMITE_USOS_DIA` limita os usos por dia (extração, agente e perguntas), somando todos os visitantes. A contagem fica em memória e recomeça se o app reiniciar.
- **Chave:** fica só nos segredos da plataforma. As mensagens de erro da tela não trazem detalhes internos, que vão para o log.

## API

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/health` | Verificação de disponibilidade |
| `POST` | `/extrair` | Recebe uma proposta e devolve os campos extraídos e validados |
| `POST` | `/cotar` | Recebe os campos validados e devolve a cotação ilustrativa |
| `POST` | `/agente` | Recebe um pedido em linguagem natural, com ou sem documento, e devolve a resposta, as ferramentas usadas e a cotação |
| `POST` | `/perguntar` | Responde uma pergunta sobre as normas, com citações conferidas |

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
    "prompt_versao": "v3",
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
| `422` | Arquivo vazio, PDF ilegível ou sem texto (nem com OCR), ou dados inválidos |
| `429` | Limite diário de usos (`LIMITE_USOS_DIA`) atingido |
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

| Versão | Mudança | Documentos 100% corretos | Campos inventados |
|---|---|---|---|
| v1 | Instrução básica + schema JSON + regra "usar `null` se não houver o dado" | 94% / 94% | 15,4% / 7,7% |
| v2 | Exemplos (few-shot) + regra explícita de quando usar `null` | 92% / 92% | 0% / 0% |
| v3 | v2 + normalização de datas, valores e prazos | **98% / 98%** | 0% / 0% |

Valores de `gemini-3.5-flash-lite` / `gemini-3.1-flash-lite` nos 50 documentos de confirmação.

- **v2:** acabou com as datas inventadas, mas os modelos passaram a devolver `null` também quando bastava calcular o prazo pelas datas de início e fim. Esse erro subiu de 4 para 9 casos (somando os dois conjuntos), e o acerto por documento não melhorou.
- **v3:** explicou que converter um dado escrito no documento não é inventar, e o erro de prazo caiu para zero.

A versão em uso é definida por `PROMPT_VERSION`.

## Avaliação

### Metodologia

- **Conjuntos:** dois grupos de 50 propostas sintéticas com gabarito, sem documentos em comum.
  - **Desenvolvimento** (`data/synthetic`, semente 42): os prompts v2 e v3 foram escritos a partir dos erros do v1 nele.
  - **Confirmação** (`data/holdout`, semente 2027): usado só depois de os prompts estarem prontos. **É dele que saem os resultados abaixo.**
- **Comparação:** cada combinação de modelo e versão de prompt processa o mesmo conjunto. A temperatura não é enviada ao Gemini, porque os modelos atuais a ignoram; por isso o resultado varia um pouco entre rodadas.
- **Métricas:**
  - **Acerto por campo:** o valor extraído é igual ao do gabarito (comparação normalizada para datas, valores e documentos).
  - **Acerto por documento:** todos os campos corretos.
  - **JSON válido:** percentual de respostas que passam na validação do Pydantic, contando as repetições.
  - **Taxa de alucinação:** campo preenchido quando o gabarito é `null`.
  - **Latência:** mediana e percentil 95.
  - **Custo por documento:** calculado a partir dos tokens usados e do preço do nível pago em `config/models.yaml`. No nível gratuito nada é cobrado.

Para reproduzir:

```bash
# conjunto de desenvolvimento
python scripts/evaluate.py --models config/models.yaml --prompts v1 v2 v3

# conjunto de confirmação
python scripts/evaluate.py --models config/models.yaml --prompts v1 v2 v3 \
  --pdfs data/holdout/synthetic --gold data/holdout/gold
```

O comando grava em `reports/` as métricas em CSV e Markdown, o acerto por campo e a lista de erros. No nível gratuito, cada conjunto (300 chamadas) levou de 15 a 20 minutos. Se a cota acabar no meio, repita com `--out` apontando para a mesma pasta: só o que falta é executado.

Os modelos pagos ficam em `config/models.yaml` com `ativo: false`, para que o comando não gere cobrança sem querer.

### Resultados

Medidos em 30/12/2026 nos 50 documentos de confirmação ([relatório completo](reports/avaliacao_holdout/relatorio.md)):

| Modelo | Prompt | Acerto por campo | Acerto por documento | JSON válido | Alucinação | Latência (p50 / p95) | Custo / doc (US$) |
|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | v1 | 99,2% | 94,0% | 98,0% | 15,4% | 1,4 s / 31,7 s | 0,00070 |
| gemini-3.5-flash-lite | v2 | 99,0% | 92,0% | 100,0% | 0,0% | 1,1 s / 21,7 s | 0,00091 |
| gemini-3.5-flash-lite | v3 | 99,8% | 98,0% | 100,0% | 0,0% | 1,0 s / 36,7 s | 0,00102 |
| gemini-3.1-flash-lite | v1 | 99,2% | 94,0% | 100,0% | 7,7% | 0,9 s / 8,4 s | 0,00048 |
| gemini-3.1-flash-lite | v2 | 99,0% | 92,0% | 100,0% | 0,0% | 1,6 s / 13,4 s | 0,00067 |
| gemini-3.1-flash-lite | v3 | 99,8% | 98,0% | 98,0% | 0,0% | 0,9 s / 5,8 s | 0,00077 |

No conjunto de desenvolvimento, o v3 chegou a 100% (3.5) e 96% (3.1) dos documentos ([relatório](reports/avaliacao_desenvolvimento/relatorio.md)).

**Principais aprendizados**

- **O v3 foi o melhor prompt nos dois modelos:** os documentos com erro caíram de 3 para 1 em cada um.
- **Mais regras não significam mais acerto.** O v2 eliminou os campos inventados, mas errou mais prazos, e o total de campos errados quase não mudou (de 15 para 14, somando os dois conjuntos).
- **Os dois modelos empataram em acerto,** e o `gemini-3.1-flash-lite` custou 24% menos por documento com o v3.
- **O prompt melhor custa mais:** os exemplos e regras do v3 aumentaram o custo por documento em 44% (3.5) e 59% (3.1) em relação ao v1.
- **O prazo e o nome do tomador concentram os erros** (24 de 33, somando os dois conjuntos). CNPJ, modalidade, valor e tribunal não erraram nenhuma vez.
- **O erro mais perigoso é o que parece certo:** em um documento, o ano do processo mudou de 2025 para 2020 e passou pela validação de formato. Por causa disso, o sistema passou a conferir o dígito verificador do processo (os números da tabela são de antes dessa mudança). Nomes e datas não têm essa proteção, e por isso a conferência humana continua no fluxo.

A [análise de erros](reports/analise_erros.md) traz os casos e as hipóteses.

**Como ler estes números**

- A amostra é pequena: 1 documento vale 2 pontos percentuais, e a taxa de alucinação usa só 13 campos `null`. Diferenças de 1 ou 2 documentos podem ser acaso.
- O p95 da latência reflete o congestionamento do nível gratuito no dia do teste, não só a velocidade do modelo.
- Só modelos Gemini foram medidos. Os clientes da Anthropic e da OpenAI estão implementados e testados com respostas simuladas, mas ainda não rodaram com chamadas reais.

## Extras

### Agente com tool calling

O modelo recebe duas ferramentas, `ler_proposta` e `calcular_cotacao`, e decide quais usar e em que ordem. O código só executa o que foi pedido, valida os argumentos e devolve o resultado ou o erro. São três cuidados:

- **O prêmio nunca é calculado pelo modelo:** vem sempre de `calcular_cotacao`.
- **O que não veio do documento é apontado.** Se a pessoa pede "com prazo de 2 anos", a tela avisa que o prazo precisa ser conferido. Essa comparação é feita pelo código.
- **Há um limite de 6 turnos** por pedido, para um laço do modelo não gastar a cota.

O agente usa o *tool calling* nativo do SDK do Gemini. Os outros provedores ainda não têm suporte a ele aqui.

### Perguntas com citação (RAG)

A base tem 97 trechos de quatro documentos públicos: a Circular SUSEP 662/2022, o Ato Conjunto TST.CSJT.CGJT 1/2019, os arts. 1º e 2º da Portaria PGFN/MF 2.044/2024 e o Manual de Seguro Garantia da SUSEP. As normas são divididas por artigo e o manual por página, para a citação apontar um lugar fácil de conferir. As origens e licenças estão em [`data/conhecimento`](data/conhecimento/README.md).

A cada pergunta, o sistema busca os 6 trechos mais próximos e pede ao modelo uma resposta com citações literais. **O código confere se cada citação existe no original.** Se nenhuma existir, a resposta é descartada e a tela diz que não encontrou.

Resultado em 10 perguntas com resposta esperada, escritas antes da primeira rodada ([respostas completas](reports/avaliacao_perguntas/resumo.md)):

| Medida | Resultado |
|---|---|
| Busca trouxe o trecho certo | 8 de 8 |
| Citou o trecho certo | 8 de 8 |
| Perguntas sem resposta nos documentos recusadas | 2 de 2 |
| **Acertos no total** | **9 de 10** |

O erro foi na pergunta "Posso usar a mesma apólice para garantir dois processos trabalhistas?". A resposta citou o artigo certo e a multa por má-fé, mas não disse "não". Dez perguntas são poucas: o número mostra que o fluxo funciona, não uma taxa de acerto geral.

### OCR para propostas escaneadas

Se o PDF não tem texto, as páginas viram imagem e passam pelo Tesseract. Antes disso, o código clareia o fundo e apaga as bordas de tabela. Sem essa limpeza, o Tesseract pulava linhas inteiras dos quadros: em 6 documentos com tabela do conjunto de desenvolvimento, só 57% das palavras eram reconhecidas. Com ela, passou a 98%. A tela avisa quando o texto veio de OCR.

Para medir, os 50 documentos de confirmação foram "digitalizados" por script: só imagem, levemente tortos, desfocados, com ruído e fundo cinza. As duas versões passaram pelo mesmo prompt (v3), em 01/01/2027:

| Modelo | Documento | Acerto por campo | Acerto por documento | Alucinação |
|---|---|---|---|---|
| gemini-3.5-flash-lite | PDF nativo | 99,8% | 98,0% | 0,0% |
| gemini-3.5-flash-lite | Escaneado | 99,2% | 94,0% | 0,0% |
| gemini-3.1-flash-lite | PDF nativo | 99,8% | 98,0% | 0,0% |
| gemini-3.1-flash-lite | Escaneado | 99,5% | 96,0% | 0,0% |

O escaneado errou 1 ou 2 documentos a mais em 50. CNPJ, processo, modalidade, valor, prazo e tribunal não tiveram erro. Os erros novos foram no nome do tomador ("EI" lido como "El") e em uma data que voltou vazia. Relatórios: [escaneado](reports/avaliacao_ocr/escaneado/relatorio.md) e [nativo](reports/avaliacao_ocr/nativo/relatorio.md).

```bash
python scripts/generate_scanned.py
python scripts/evaluate.py --prompts v3 --pdfs data/scanned --gold data/holdout/gold
```

## Uso responsável de dados e de IA

- **Sem dados reais.** Todos os documentos são sintéticos e os CNPJs e números de processo são fictícios. Nenhum dado pessoal ou de cliente é usado, em linha com a LGPD.
- **Humano na decisão.** A saída do modelo é uma sugestão. A interface mostra os campos extraídos e as pendências para conferência antes de qualquer cotação.
- **Sem invenção de dados.** O prompt exige `null` quando a informação não está no documento, e a taxa de alucinação é medida na avaliação.
- **Rastreabilidade.** Cada resposta guarda o modelo, a versão do prompt e a latência, para que qualquer resultado possa ser reproduzido e auditado.
- **Chaves e segredos** ficam apenas em variáveis de ambiente.

## Limitações

- Os documentos sintéticos são mais regulares do que propostas reais. O desempenho em documentos reais, com layouts variados e digitalizações ruins, tende a ser pior.
- O OCR foi medido em digitalizações simuladas. Fotos tortas, carimbos e escrita à mão não foram testados, e só as 5 primeiras páginas são lidas.
- As perguntas cobrem só os quatro documentos da base, na versão em que foram baixados (01/01/2027). Normas mudam: confira o original. A resposta não é orientação jurídica.
- A cotação é ilustrativa e não deve ser usada para precificar seguros.
- Os resultados dependem dos modelos e versões testados na data da avaliação e podem mudar.

## Roadmap

- [x] Gerador de propostas sintéticas com gabarito
- [x] Extração com saída estruturada e validação
- [x] API FastAPI (`/extrair`, `/cotar`)
- [x] Interface web
- [x] Script de avaliação e relatório comparativo
- [x] Demonstração em GIF
- [ ] Deploy
- [x] **Extra:** perguntas e respostas sobre seguro garantia com RAG (embeddings), citando o trecho usado
- [x] **Extra:** agente simples com *tool calling*, em que o modelo decide quando chamar a função de cotação
- [x] **Extra:** OCR para documentos escaneados

## Contribuição

Sugestões e issues são bem-vindas. Para mudanças maiores, abra uma issue antes para discutirmos.

## Licença

Distribuído sob a licença MIT. Veja o arquivo `LICENSE`. Os documentos de `data/conhecimento/originais` não fazem parte dela: têm [origem e licença próprias](data/conhecimento/README.md).

## Autor

**Diego Rosa da Silva**
[LinkedIn](https://www.linkedin.com/in/rdiegosilva)
