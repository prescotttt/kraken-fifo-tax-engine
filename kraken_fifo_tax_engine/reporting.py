"""
kraken_fifo_tax_engine.reporting
=====================
Human-readable console report and CSV export for disposal records.
"""

import csv
from collections import defaultdict, deque
from decimal import Decimal
from typing import Dict, List

from .models import DisposalRecord, FIFOLot


def _fmt_units(d: Decimal, dp: int = 8) -> str:
    """Format a Decimal number of units with a fixed number of decimal places."""
    return f"{d:.{dp}f}"


def _fmt_usd(d: Decimal) -> str:
    """Format a Decimal number of USD with 2 decimal places and commas."""
    return f"{d:,.2f}"


def _fmt_date(dt) -> str:
    """Format a date or datetime object as a string, truncating to seconds."""
    return str(dt)[:19]


def _aggregate_by_ticker(
    disposals: List[DisposalRecord],
) -> Dict[str, Dict]:
    """Aggregate disposal records by ticker, summing proceeds, cost, and gain/loss."""
    summary: Dict[str, Dict] = defaultdict(
        lambda: {"proceeds": Decimal("0"), "cost": Decimal("0"),
                 "gain": Decimal("0"), "lots": 0}
    )
    for d in disposals:
        s = summary[d.ticker]
        s["proceeds"] += d.proceeds
        s["cost"]     += d.cost_basis
        s["gain"]     += d.gain_loss
        s["lots"]     += 1
    return summary


_COL = (
    f"{'Sell Date':<20} {'Ticker':<8} {'Units Sold':>18} "
    f"{'Buy Date':<20} {'Proceeds $':>12} {'Cost Basis $':>13} "
    f"{'Gain/Loss $':>12} {'Buy TxID':<25} Sell TxID"
)
_SEP = "-" * len(_COL)
_BAR = "=" * len(_COL)


def _print_disposal_row(d: DisposalRecord) -> None:
    print(
        f"{_fmt_date(d.sell_date):<20} {d.ticker:<8} "
        f"{_fmt_units(d.units_sold):>18} "
        f"{_fmt_date(d.buy_date):<20} "
        f"{_fmt_usd(d.proceeds):>12} {_fmt_usd(d.cost_basis):>13} "
        f"{_fmt_usd(d.gain_loss):>12} "
        f"{d.buy_txid:<25} {d.sell_txid}"
    )


def _print_totals(disposals: List[DisposalRecord]) -> None:
    total_proceeds = sum((d.proceeds   for d in disposals), Decimal("0"))
    total_cost     = sum((d.cost_basis for d in disposals), Decimal("0"))
    total_gain     = sum((d.gain_loss  for d in disposals), Decimal("0"))

    print(f"\nTOTALS")
    print(f"  Total Proceeds   : ${_fmt_usd(total_proceeds)}")
    print(f"  Total Cost Basis : ${_fmt_usd(total_cost)}")
    print(f"  Net Gain / Loss  : ${_fmt_usd(total_gain)}")


def _print_by_asset(disposals: List[DisposalRecord]) -> None:
    summary = _aggregate_by_ticker(disposals)
    col_w = 14

    print(f"\nBY ASSET")
    print(
        f"  {'Ticker':<8} {'# Lots':>6}  "
        f"{'Proceeds':>{col_w}}  {'Cost Basis':>{col_w}}  {'Net G/L':>{col_w}}"
    )
    print("  " + "-" * (8 + 8 + (col_w + 2) * 3))

    for ticker, v in sorted(summary.items()):
        print(
            f"  {ticker:<8} {v['lots']:>6}  "
            f"${_fmt_usd(v['proceeds']):>{col_w - 1}}  "
            f"${_fmt_usd(v['cost']):>{col_w - 1}}  "
            f"${_fmt_usd(v['gain']):>{col_w - 1}}"
        )


def _print_open_positions(open_lots: Dict[str, deque]) -> None:
    print(f"\nREMAINING (OPEN) POSITIONS")
    for ticker, lot_queue in sorted(open_lots.items()):
        if not lot_queue:
            continue
        total_units = sum(lot.units for lot in lot_queue)
        total_cost  = sum(lot.units * lot.cost_per_unit for lot in lot_queue)
        print(
            f"  {ticker:<8}  {_fmt_units(total_units)} units  "
            f"(cost basis ${_fmt_usd(total_cost)})"
        )


def print_report(
    disposals: List[DisposalRecord],
    open_lots: Dict[str, deque],
) -> None:
    """Print the full FIFO report to stdout."""
    print(f"\n{_BAR}")
    print("KRAKEN FIFO CAPITAL GAINS / LOSS REPORT")
    print(_BAR)
    print(_COL)
    print(_SEP)

    for d in disposals:
        _print_disposal_row(d)

    print(_SEP)
    _print_totals(disposals)
    _print_by_asset(disposals)
    _print_open_positions(open_lots)


_CSV_HEADERS = [
    "sell_date", "ticker", "units_sold",
    "buy_date", "proceeds_usd", "cost_basis_usd", "gain_loss_usd",
    "buy_txid", "sell_txid",
]


def write_csv(disposals: List[DisposalRecord], path: str) -> None:
    """Write disposal records to a CSV file."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(_CSV_HEADERS)
        for d in disposals:
            writer.writerow([
                _fmt_date(d.sell_date),
                d.ticker,
                f"{d.units_sold:.8f}",
                _fmt_date(d.buy_date),
                f"{d.proceeds:.2f}",
                f"{d.cost_basis:.2f}",
                f"{d.gain_loss:.2f}",
                d.buy_txid,
                d.sell_txid,
            ])
    print(f"\nResults written to: {path}")

