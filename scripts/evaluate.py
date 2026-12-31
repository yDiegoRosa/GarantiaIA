"""Compara modelos e versões de prompt no mesmo conjunto e gera o relatório em reports/.

As chamadas aos provedores são reais: gastam a cota gratuita ou são cobradas.

Exemplos:
    python scripts/evaluate.py --models config/models.yaml --prompts v1 v2 v3
    python scripts/evaluate.py --prompts v3 --limite 5
    python scripts/evaluate.py --prompts v1 v2 v3 --out reports/avaliacao_X   # retoma
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.core.config import Settings  # noqa: E402
from app.evaluation.avaliacao import (  # noqa: E402
    ErroModelos,
    ModeloAvaliado,
    carregar_modelos,
    executar_avaliacao,
    formatar_metricas,
    gravar_relatorio,
)
from app.extraction.lote import carregar_gabarito  # noqa: E402
from app.extraction.prompts import ErroPrompt, carregar_prompt  # noqa: E402
from app.llm import LLMClient, criar_cliente  # noqa: E402


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", type=Path, default=RAIZ / "config" / "models.yaml")
    parser.add_argument("--prompts", nargs="+", default=["v1", "v2", "v3"], metavar="VERSAO")
    parser.add_argument(
        "--pdfs", type=Path, default=RAIZ / "data" / "synthetic", help="pasta dos documentos"
    )
    parser.add_argument(
        "--gold", type=Path, default=RAIZ / "data" / "gold", help="pasta dos gabaritos"
    )
    parser.add_argument("--limite", type=int, help="usa só os primeiros N documentos")
    parser.add_argument(
        "--out",
        type=Path,
        help="pasta do relatório; se já existir, continua de onde parou (mesmos prompts)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = criar_parser().parse_args(argv)
    try:
        config = Settings(_env_file=RAIZ / ".env")
        modelos = carregar_modelos(args.models)
        for prompt in args.prompts:
            carregar_prompt(prompt)
    except (ErroModelos, ErroPrompt, ValidationError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2

    pdfs = sorted(args.pdfs.glob("*.pdf"))[: args.limite]
    gabaritos = {pdf.stem: carregar_gabarito(args.gold, pdf.stem) for pdf in pdfs}
    if not pdfs or None in gabaritos.values():
        print(f"Erro: sem PDFs em {args.pdfs} ou sem gabarito em {args.gold}", file=sys.stderr)
        return 2

    def criar(item: ModeloAvaliado) -> LLMClient:
        return criar_cliente(
            config.model_copy(update={"llm_provider": item.provedor, "llm_model": item.modelo})
        )

    momento = datetime.now().strftime("%Y%m%d-%H%M%S")
    dir_saida = args.out or RAIZ / "reports" / f"avaliacao_{momento}"
    print(
        f"{len(modelos)} modelo(s) x {len(args.prompts)} prompt(s) x {len(pdfs)} documentos "
        f"-> {dir_saida}",
        flush=True,
    )
    rodadas, falhas = executar_avaliacao(
        modelos,
        args.prompts,
        pdfs,
        args.gold,
        dir_saida,
        criar,
        avisar=lambda mensagem: print(mensagem, flush=True),
    )
    if not rodadas:
        print("Erro: nenhuma combinação produziu resultados.", file=sys.stderr)
        return 1

    metricas = gravar_relatorio(rodadas, gabaritos, len(pdfs), falhas, dir_saida)
    print(f"\n{formatar_metricas(metricas)}\n\nRelatório: {dir_saida / 'relatorio.md'}")
    if falhas:
        print("Há rodadas incompletas. Para continuar, repita com --out.", file=sys.stderr)
    return 1 if falhas else 0


if __name__ == "__main__":
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8")  # o console do Windows pode não usar UTF-8
    raise SystemExit(main())
