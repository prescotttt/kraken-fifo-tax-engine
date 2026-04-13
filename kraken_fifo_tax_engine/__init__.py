"""
kraken_fifo_tax_engine
===========
FIFO capital-gains calculator for Kraken exchange ledger exports.

Public API
----------
    from kraken_fifo_tax_engine import parse_csv, parse_pdf_text, pair_trades, run_fifo
    from kraken_fifo_tax_engine import print_report, write_csv
    from kraken_fifo_tax_engine.models import LedgerRow, TradePair, FIFOLot, DisposalRecord
"""

from .models    import LedgerRow, TradePair, FIFOLot, DisposalRecord
from .parsers   import parse_csv, parse_pdf_text
from .pairing   import pair_trades
from .fifo      import run_fifo
from .reporting import print_report, write_csv

__all__ = [
    "LedgerRow", "TradePair", "FIFOLot", "DisposalRecord",
    "parse_csv", "parse_pdf_text",
    "pair_trades",
    "run_fifo",
    "print_report", "write_csv",
]

