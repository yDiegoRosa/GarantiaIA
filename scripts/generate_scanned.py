"""Gera versões "escaneadas" (só imagem) de propostas em PDF, para avaliar o OCR.

python scripts/generate_scanned.py
python scripts/generate_scanned.py --pdfs data/synthetic --out data/scanned_dev
"""

import argparse
import sys
from pathlib import Path
from random import Random

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from app.synthetic.digitalizacao import digitalizar  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pdfs", type=Path, default=RAIZ / "data" / "holdout" / "synthetic")
    parser.add_argument("--out", type=Path, default=RAIZ / "data" / "scanned")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    pdfs = sorted(args.pdfs.glob("*.pdf"))
    if not pdfs:
        parser.error(f"nenhum PDF em {args.pdfs}")
    args.out.mkdir(parents=True, exist_ok=True)
    for pdf in pdfs:
        # A semente inclui o nome: o resultado não depende de quais arquivos estão na pasta
        rng = Random(f"{args.seed}-{pdf.name}")
        (args.out / pdf.name).write_bytes(digitalizar(pdf.read_bytes(), rng))
    print(f"{len(pdfs)} PDFs escaneados em {args.out}")


if __name__ == "__main__":
    main()
