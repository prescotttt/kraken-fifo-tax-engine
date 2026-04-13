"""
kraken_fifo_tax_engine.__main__
====================
CLI entry point.  Run as:

    python -m kraken_fifo_tax_engine [ledger.csv] [--output results.csv]
    python main.py        [ledger.csv] [--output results.csv]
"""

import argparse
import sys
import pdfplumber
from pathlib import Path

from kraken_fifo_tax_engine import (
    parse_csv,
    parse_pdf_text,
    pair_trades,
    run_fifo,
    print_report,
    write_csv,
)

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kraken_fifo_tax_engine",
        description="Kraken FIFO capital-gains calculator",
    )
    p.add_argument(
        "input",
        nargs="?",
        metavar="LEDGER",
        help=(
            "Path to a Kraken ledger CSV export, or a plain-text file "
            "extracted from the Kraken PDF ledger. "
        ),
    )
    p.add_argument(
        "--output", "-o",
        metavar="FILE",
        default=None,
        help="Write disposal records to this CSV file.",
    )
    return p


def load_rows(path: Path):
    """Load ledger rows from a file, using the appropriate parser."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        print(f"Parsing CSV: {path}")
        return parse_csv(str(path))
    else:
        print(f"Parsing text ledger: {path}")
        return parse_pdf_text(read_pdf(path))

def read_pdf(path):
    text = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text.append(page.extract_text() or "")
    return "\n".join(text)

def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if not args.input:
        print("Error: ledger file path is required", file=sys.stderr)
        sys.exit(1)

    input_path = Path(args.input)

    if not input_path.exists():
        print(f"Error: file not found: {input_path}", file=sys.stderr)
        return 1

    rows = load_rows(input_path)
    print(f"  {len(rows)} ledger rows loaded.")

    pairs = pair_trades(rows)
    buys  = sum(1 for p in pairs if p.direction == "buy")
    sells = sum(1 for p in pairs if p.direction == "sell")
    print(f"  {len(pairs)} trade events identified ({buys} buys, {sells} sells).")

    disposals, open_lots = run_fifo(pairs)
    print(f"  {len(disposals)} disposal records generated.\n")

    print_report(disposals, open_lots)
    if args.output:
        write_csv(disposals, args.output)

    return 0

if __name__ == "__main__":
    sys.exit(main())

