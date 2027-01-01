# Avaliação comparativa

50 documentos por combinação de modelo e prompt.

## Métricas

| Modelo                | Prompt   | Acerto por campo   | Acerto por documento   | JSON válido   | Alucinação   | Latência p50 / p95   | Custo / doc (US$)   |
|:----------------------|:---------|:-------------------|:-----------------------|:--------------|:-------------|:---------------------|:--------------------|
| gemini-3.5-flash-lite | v3       | 99,2%              | 94,0%                  | 100,0%        | 0,0%         | 1,6 s / 33,4 s       | 0,00101             |
| gemini-3.1-flash-lite | v3       | 99,5%              | 96,0%                  | 96,2%         | 0,0%         | 0,9 s / 1,4 s        | 0,00078             |

O custo usa o preço do nível pago de `config/models.yaml`.

## Acerto por campo

| modelo                | prompt   | tomador_nome   | tomador_documento   | numero_processo   | modalidade   | valor_garantia   | vigencia_inicio   | vigencia_meses   | tribunal   |
|:----------------------|:---------|:---------------|:--------------------|:------------------|:-------------|:-----------------|:------------------|:-----------------|:-----------|
| gemini-3.5-flash-lite | v3       | 96,0%          | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 98,0%             | 100,0%           | 100,0%     |
| gemini-3.1-flash-lite | v3       | 96,0%          | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 100,0%            | 100,0%           | 100,0%     |
