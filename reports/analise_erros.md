# Análise de erros

Rodadas de 30/12/2026 com `gemini-3.5-flash-lite` e `gemini-3.1-flash-lite`, prompts v1, v2 e v3, em 100 documentos sintéticos: 50 de desenvolvimento (`data/synthetic`) e 50 de confirmação (`data/holdout`). São 600 extrações e 4.800 campos, com **33 campos errados**.

Fonte: `erros.csv` em [avaliacao_desenvolvimento](avaliacao_desenvolvimento/erros.csv) e [avaliacao_holdout](avaliacao_holdout/erros.csv). As causas abaixo são **hipóteses** formuladas a partir do texto dos documentos, não conclusões testadas.

## Campos que mais erram

| Campo | v1 | v2 | v3 | Total |
|---|---|---|---|---|
| `vigencia_meses` | 4 | 9 | 0 | 13 |
| `tomador_nome` | 5 | 3 | 3 | 11 |
| `vigencia_inicio` | 6 | 0 | 0 | 6 |
| `numero_processo` | 0 | 2 | 1 | 3 |
| **Total** | **15** | **14** | **4** | **33** |

`tomador_documento`, `modalidade`, `valor_garantia` e `tribunal` não tiveram nenhum erro.

## Os 5 erros mais comuns

### 1. Prazo não calculado (13 casos: 4 no v1, 9 no v2, 0 no v3)

O documento traz início e fim da vigência, sem o prazo, e o modelo devolve `null`. Todos os 13 casos são desse tipo. Exemplo: início em 14/09/2026 e término em 14/09/2027 deveria dar 12 meses.

**Hipótese:** o modelo trata a conta como invenção de dado. A regra rígida de `null` do v2 reforçou isso e mais que dobrou o erro. O v3 diz que converter não é inventar e ensina a contar os meses, e o erro sumiu.

### 2. Nome cortado (8 casos: 3 no v1, 3 no v2, 2 no v3)

"da Mota - ME" vira "Mota - ME". Acontece com razões sociais que começam com "da" (3 documentos).

**Hipótese:** o modelo lê "da" como preposição ligada ao rótulo ("Razão social **da** Mota"), e não como parte do nome. O exemplo do prompt cobre só o rótulo "Tomador". Nomes assim vêm do gerador e devem ser raros em propostas reais.

### 3. Data de emissão usada como início da vigência (6 casos, todos no v1)

O documento não informa o início, e o modelo usa a única data que encontra.

**Hipótese:** sem orientação, o modelo prefere preencher a deixar vazio. A regra do v2 que separa emissão de vigência eliminou o erro.

### 4. Número do processo só com dígitos (3 casos: 2 no v2, 1 no v3)

Quando o processo vem sem máscara (`97386062020255086648`), o modelo devolve `null` ou erra ao inserir a pontuação. No v3, o ano 2025 virou 2020.

**Hipótese:** reescrever 20 dígitos com pontuação é propenso a erro para um modelo de linguagem. A troca de dígito é o erro mais perigoso da lista, porque **o resultado parece válido** e passa pela validação de formato.

### 5. Rótulo incluído no nome (2 casos, ambos no v1)

"Tomador da Conceição S/A" em vez de "da Conceição S/A".

**Hipótese:** no texto extraído do PDF, o rótulo e o valor da tabela ficam na mesma linha, sem separador. O exemplo do v2 com essa situação eliminou o erro.

Houve ainda 1 caso isolado no v3: "razão social em atualização cadastral" foi lido como se fosse o nome.

## O que a validação evitou

Em 3 das 600 extrações a primeira resposta foi recusada pelo Pydantic por formato inválido (dois números de processo e um CNPJ). A repetição automática devolveu o formato certo nas três.

## Correção aplicada: dígito verificador do processo

O padrão CNJ tem dois dígitos de controle, e a validação passou a conferi-los depois destas rodadas. As tabelas acima mostram os resultados **sem** essa regra.

- **Nas 600 extrações gravadas:** a regra recusa a única com número de processo errado (item 4) e aceita as 555 com número certo.
- **Com o modelo real:** o documento do item 4 foi processado 5 vezes com `gemini-3.1-flash-lite` e o v3. O ano saiu errado em 4 delas. A repetição corrigiu 1, e nas outras 3 o processo virou pendência, com os demais campos mantidos.

Repetir nem sempre resolve, porque o modelo tende a cometer o mesmo erro. O ganho principal é que o número errado não passa mais sem aviso.

## Próximos passos sugeridos

1. **Pedir o processo e o CNPJ como estão no documento.** O schema já aceita só dígitos e aplica a máscara em código, sem depender do modelo. Isso atacaria a causa do item 4.
2. **Incluir um exemplo com "Razão social da ...".** Como estes erros já foram vistos, a melhora deve ser medida em um conjunto novo, com outra semente.
