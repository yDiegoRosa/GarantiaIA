# Avaliação comparativa

50 documentos por combinação de modelo e prompt.

## Métricas

| Modelo                | Prompt   | Acerto por campo   | Acerto por documento   | JSON válido   | Alucinação   | Latência p50 / p95   | Custo / doc (US$)   |
|:----------------------|:---------|:-------------------|:-----------------------|:--------------|:-------------|:---------------------|:--------------------|
| gemini-3.5-flash-lite | v1       | 99,2%              | 94,0%                  | 98,0%         | 15,4%        | 1,4 s / 31,7 s       | 0,00070             |
| gemini-3.5-flash-lite | v2       | 99,0%              | 92,0%                  | 100,0%        | 0,0%         | 1,1 s / 21,7 s       | 0,00091             |
| gemini-3.5-flash-lite | v3       | 99,8%              | 98,0%                  | 100,0%        | 0,0%         | 1,0 s / 36,7 s       | 0,00102             |
| gemini-3.1-flash-lite | v1       | 99,2%              | 94,0%                  | 100,0%        | 7,7%         | 0,9 s / 8,4 s        | 0,00048             |
| gemini-3.1-flash-lite | v2       | 99,0%              | 92,0%                  | 100,0%        | 0,0%         | 1,6 s / 13,4 s       | 0,00067             |
| gemini-3.1-flash-lite | v3       | 99,8%              | 98,0%                  | 98,0%         | 0,0%         | 0,9 s / 5,8 s        | 0,00077             |

O custo usa o preço do nível pago de `config/models.yaml`.

## Acerto por campo

| modelo                | prompt   | tomador_nome   | tomador_documento   | numero_processo   | modalidade   | valor_garantia   | vigencia_inicio   | vigencia_meses   | tribunal   |
|:----------------------|:---------|:---------------|:--------------------|:------------------|:-------------|:-----------------|:------------------|:-----------------|:-----------|
| gemini-3.5-flash-lite | v1       | 98,0%          | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 96,0%             | 100,0%           | 100,0%     |
| gemini-3.5-flash-lite | v2       | 98,0%          | 100,0%              | 98,0%             | 100,0%       | 100,0%           | 100,0%            | 96,0%            | 100,0%     |
| gemini-3.5-flash-lite | v3       | 98,0%          | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 100,0%            | 100,0%           | 100,0%     |
| gemini-3.1-flash-lite | v1       | 98,0%          | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 98,0%             | 98,0%            | 100,0%     |
| gemini-3.1-flash-lite | v2       | 98,0%          | 100,0%              | 98,0%             | 100,0%       | 100,0%           | 100,0%            | 96,0%            | 100,0%     |
| gemini-3.1-flash-lite | v3       | 100,0%         | 100,0%              | 98,0%             | 100,0%       | 100,0%           | 100,0%            | 100,0%           | 100,0%     |
