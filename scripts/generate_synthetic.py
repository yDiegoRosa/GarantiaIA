"""Gera propostas sintéticas de Seguro Garantia Judicial (PDF) e seus gabaritos (JSON).

Exemplos:
    python scripts/generate_synthetic.py --n 50
    python scripts/generate_synthetic.py --n 10 --seed 7 --layout formal --txt
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app.synthetic.generator import SEED_PADRAO  # noqa: E402
from app.synthetic.lote import DIR_GOLD_PADRAO, DIR_PDF_PADRAO, MANIFESTO, gerar_lote  # noqa: E402
from app.synthetic.templates import LAYOUTS  # noqa: E402


def _inteiro_positivo(valor: str) -> int:
    numero = int(valor)
    if numero < 1:
        raise argparse.ArgumentTypeError("deve ser um inteiro maior ou igual a 1")
    return numero


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--n", type=_inteiro_positivo, default=50, help="quantidade (padrão: 50)")
    parser.add_argument("--seed", type=int, default=SEED_PADRAO, help="semente (padrão: 42)")
    parser.add_argument("--out", type=Path, default=DIR_PDF_PADRAO, help="pasta dos PDFs")
    parser.add_argument("--gold", type=Path, default=DIR_GOLD_PADRAO, help="pasta dos gabaritos")
    parser.add_argument(
        "--layout", choices=list(LAYOUTS), help="usa um único layout (padrão: rodízio)"
    )
    parser.add_argument("--txt", action="store_true", help="salva também a versão em texto")
    parser.add_argument(
        "--manter", action="store_true", help="não apaga arquivos proposta_* de execuções antigas"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = criar_parser().parse_args(argv)
    itens = gerar_lote(
        n=args.n,
        seed=args.seed,
        dir_pdf=args.out,
        dir_gold=args.gold,
        layout=args.layout,
        salvar_txt=args.txt,
        limpar=not args.manter,
    )
    por_layout = ", ".join(
        f"{nome}: {qtd}" for nome, qtd in Counter(i.layout for i in itens).items()
    )
    print(f"{len(itens)} PDFs gerados em {args.out} (semente {args.seed})")
    print(f"{len(itens)} gabaritos gerados em {args.gold}")
    print(f"Layouts -> {por_layout}")
    print(f"Manifesto: {args.out / MANIFESTO}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
