"""Mede as respostas com citação em 10 perguntas com resposta esperada.

python scripts/evaluate_questions.py

Grava reports/avaliacao_perguntas/respostas.json e resumo.md.
"""

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from app.core.config import get_settings  # noqa: E402
from app.llm import LLMError, criar_cliente  # noqa: E402
from app.rag.indice import Indice, Vetorizador  # noqa: E402
from app.rag.perguntas import responder  # noqa: E402
from app.schemas import RespostaPergunta  # noqa: E402


def avaliar(item: dict, resposta: RespostaPergunta) -> dict:
    """Confere a busca, a citação e a resposta de uma pergunta."""
    corretos = set(item["trechos"])
    texto = resposta.resposta.casefold()
    linha = {
        "id": item["id"],
        "pergunta": item["pergunta"],
        "esperado": item["esperado"],
        "encontrou": resposta.encontrou,
        "resposta": resposta.resposta,
        "citacoes": [c.model_dump() for c in resposta.citacoes],
        "trechos_consultados": resposta.trechos_consultados,
        "tentativas": resposta.meta.tentativas,
    }
    if item["esperado"] is None:
        # Nada nos documentos responde: o certo é dizer que não encontrou
        return linha | {"busca": None, "citacao": None, "acertou": not resposta.encontrou}
    busca = bool(corretos & set(resposta.trechos_consultados))
    citacao = any(c.trecho in corretos for c in resposta.citacoes)
    termos = all(any(t.casefold() in texto for t in opcoes) for opcoes in item["termos"])
    acertou = resposta.encontrou and citacao and termos
    return linha | {"busca": busca, "citacao": citacao, "acertou": acertou}


def montar_resumo(linhas: list[dict], modelo: str) -> str:
    def marca(valor: bool | None) -> str:
        return "–" if valor is None else "sim" if valor else "**não**"

    com_resposta = [x for x in linhas if x["esperado"] is not None]
    acertos = sum(x["acertou"] for x in linhas)
    tabela = [
        f"| {x['id']} | {x['pergunta']} | {x['esperado'] or 'Não está nos documentos'} "
        f"| {marca(x['busca'])} | {marca(x['citacao'])} | {marca(x['acertou'])} |"
        for x in linhas
    ]
    return "\n".join(
        [
            "# Perguntas com citação",
            "",
            f"Modelo: `{modelo}`. Acertos: **{acertos} de {len(linhas)}**.",
            "",
            f"- Busca trouxe o trecho certo: {sum(x['busca'] for x in com_resposta)} "
            f"de {len(com_resposta)}",
            f"- Citou o trecho certo: {sum(x['citacao'] for x in com_resposta)} "
            f"de {len(com_resposta)}",
            "",
            "| | Pergunta | Resposta esperada | Busca | Citação | Acertou |",
            "|---|---|---|:-:|:-:|:-:|",
            *tabela,
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--perguntas", type=Path, default=RAIZ / "data" / "perguntas" / "perguntas.json"
    )
    parser.add_argument("--out", type=Path, default=RAIZ / "reports" / "avaliacao_perguntas")
    args = parser.parse_args()

    config = get_settings()
    itens = json.loads(args.perguntas.read_text(encoding="utf-8"))
    linhas = []
    try:
        cliente = criar_cliente(config)
        vetorizador = Vetorizador(config.gemini_api_key, max_esperas=2)
        indice = Indice.carregar()
        for item in itens:
            resposta = responder(item["pergunta"], indice, vetorizador, cliente)
            linhas.append(avaliar(item, resposta))
            print(f"{item['id']}: {'certo' if linhas[-1]['acertou'] else 'errado'}", flush=True)
    except LLMError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "respostas.json").write_text(
        json.dumps(linhas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (args.out / "resumo.md").write_text(montar_resumo(linhas, cliente.modelo), encoding="utf-8")
    print(f"{sum(x['acertou'] for x in linhas)} de {len(linhas)} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
