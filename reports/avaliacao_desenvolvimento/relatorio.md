# Avaliação comparativa

50 documentos por combinação de modelo e prompt.

## Métricas

| Modelo                | Prompt   | Acerto por campo   | Acerto por documento   | JSON válido   | Alucinação   | Latência p50 / p95   | Custo / doc (US$)   |
|:----------------------|:---------|:-------------------|:-----------------------|:--------------|:-------------|:---------------------|:--------------------|
| gemini-3.5-flash-lite | v1       | 98,8%              | 90,0%                  | 100,0%        | 14,3%        | 2,0 s / 34,3 s       | 0,00069             |
| gemini-3.5-flash-lite | v2       | 99,5%              | 96,0%                  | 100,0%        | 0,0%         | 1,2 s / 35,1 s       | 0,00091             |
| gemini-3.5-flash-lite | v3       | 100,0%             | 100,0%                 | 100,0%        | 0,0%         | 4,9 s / 32,1 s       | 0,00101             |
| gemini-3.1-flash-lite | v1       | 99,0%              | 92,0%                  | 100,0%        | 7,1%         | 0,8 s / 5,1 s        | 0,00048             |
| gemini-3.1-flash-lite | v2       | 99,0%              | 92,0%                  | 100,0%        | 0,0%         | 0,9 s / 3,1 s        | 0,00067             |
| gemini-3.1-flash-lite | v3       | 99,5%              | 96,0%                  | 98,0%         | 7,1%         | 0,9 s / 1,8 s        | 0,00077             |

O custo usa o preço do nível pago de `config/models.yaml`.

## Acerto por campo

| modelo                | prompt   | tomador_nome   | tomador_documento   | numero_processo   | modalidade   | valor_garantia   | vigencia_inicio   | vigencia_meses   | tribunal   |
|:----------------------|:---------|:---------------|:--------------------|:------------------|:-------------|:-----------------|:------------------|:-----------------|:-----------|
| gemini-3.5-flash-lite | v1       | 96,0%          | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 96,0%             | 98,0%            | 100,0%     |
| gemini-3.5-flash-lite | v2       | 100,0%         | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 100,0%            | 96,0%            | 100,0%     |
| gemini-3.5-flash-lite | v3       | 100,0%         | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 100,0%            | 100,0%           | 100,0%     |
| gemini-3.1-flash-lite | v1       | 98,0%          | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 98,0%             | 96,0%            | 100,0%     |
| gemini-3.1-flash-lite | v2       | 98,0%          | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 100,0%            | 94,0%            | 100,0%     |
| gemini-3.1-flash-lite | v3       | 96,0%          | 100,0%              | 100,0%            | 100,0%       | 100,0%           | 100,0%            | 100,0%           | 100,0%     |
