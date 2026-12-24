"""Extrai os campos de propostas em PDF usando o LLM configurado.

As chamadas ao provedor são reais e cobradas.

Exemplos:
    python scripts/extract.py data/synthetic/proposta_001.pdf --provider openai
    python scripts/extract.py --todos --provider openai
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
from app.extraction.lote import ARQUIVO_ERROS, ARQUIVO_RESULTADOS, executar_lote  # noqa: E402
from app.extraction.pdf import ErroLeituraPDF, extrair_texto  # noqa: E402
from app.extraction.pipeline import extrair_proposta  # noqa: E402
from app.extraction.prompts import ErroPrompt, carregar_prompt  # noqa: E402
from app.llm import LLMError, criar_cliente  # noqa: E402

DIR_PDF = RAIZ / "data" / "synthetic"
DIR_GOLD = RAIZ / "data" / "gold"
DIR_REPORTS = RAIZ / "reports"


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    alvo = parser.add_mutually_exclusive_group(required=True)
    alvo.add_argument("pdf", type=Path, nargs="?", help="um PDF: imprime o resultado em JSON")
    alvo.add_argument(
        "--todos", action="store_true", help="processa data/synthetic e salva em reports/"
    )
    parser.add_argument("--provider", help="substitui LLM_PROVIDER")
    parser.add_argument("--model", help="substitui LLM_MODEL")
    parser.add_argument("--prompt", help="substitui PROMPT_VERSION")
    parser.add_argument("--out", type=Path, help="pasta de saída da rodada (com --todos)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = criar_parser().parse_args(argv)
    substituicoes = {
        "llm_provider": args.provider,
        "llm_model": args.model,
        "prompt_version": args.prompt,
    }
    try:
        config = Settings(_env_file=RAIZ / ".env", **{k: v for k, v in substituicoes.items() if v})
        carregar_prompt(config.prompt_version)
        cliente = criar_cliente(config)

        if args.pdf:
            resultado = extrair_proposta(extrair_texto(args.pdf), cliente, config.prompt_version)
            print(resultado.model_dump_json(indent=2))
            return 1 if resultado.erro else 0

        pdfs = sorted(DIR_PDF.glob("*.pdf"))
        if not pdfs:
            print(f"Nenhum PDF em {DIR_PDF}", file=sys.stderr)
            return 1
        nome_modelo = cliente.modelo.replace("/", "-").replace(":", "-")
        momento = datetime.now().strftime("%Y%m%d-%H%M%S")
        dir_saida = args.out or DIR_REPORTS / f"{config.prompt_version}_{nome_modelo}_{momento}"

        print(f"{len(pdfs)} documentos | {cliente.provedor}/{cliente.modelo} -> {dir_saida}")
        resumo = executar_lote(
            pdfs,
            cliente,
            config.prompt_version,
            dir_saida,
            DIR_GOLD,
            ao_processar=lambda doc, situacao: print(f"  {doc}: {situacao}", flush=True),
        )
    except (LLMError, ErroPrompt, ErroLeituraPDF, ValidationError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2

    print(
        f"\nProcessados: {resumo.processados} | com erro: {resumo.com_erro} | "
        f"com divergência do gabarito: {resumo.com_divergencia}"
    )
    print(f"Tokens: {resumo.tokens_entrada} de entrada, {resumo.tokens_saida} de saída")
    print(f"Resultados: {dir_saida / ARQUIVO_RESULTADOS}")
    print(f"Conferência: {dir_saida / ARQUIVO_ERROS}")
    return 0


if __name__ == "__main__":
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8")  # o console do Windows pode não usar UTF-8
    raise SystemExit(main())
