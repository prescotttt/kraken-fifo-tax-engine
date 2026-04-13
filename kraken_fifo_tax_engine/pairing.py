"""
kraken_fifo_tax_engine.pairing
===================
Converts raw LedgerRows into TradePair objects by matching
the crypto side of each trade to its corresponding USD side.

Kraken emits two rows per trade execution, sharing the same timestamp:
  • one crypto row  (BTC / ADA / etc.)
  • one USD row     (the dollar amount paid or received)

This groups by exact datetime and pair them by sign compatibility:
  buy  → crypto_amount > 0  and  usd_amount < 0
  sell → crypto_amount < 0  and  usd_amount > 0
"""

import sys
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Dict, List

from .models import LedgerRow, TradePair


def _sign_compatible(crypto_amount: Decimal, usd_amount: Decimal) -> bool:
    """True when the crypto and USD signs indicate a coherent buy or sell."""
    is_buy  = crypto_amount > 0 and usd_amount < 0
    is_sell = crypto_amount < 0 and usd_amount > 0
    return is_buy or is_sell


def _direction(crypto_amount: Decimal) -> str:
    return "buy" if crypto_amount > 0 else "sell"


"""
Match each crypto ledger row with its USD counterpart.

Only rows with raw_type == "Trade" are considered.
Rows are grouped by exact datetime; within each group every
crypto row is matched to one compatible USD row (first-fit).

Returns a list of TradePair objects sorted chronologically.
"""
def pair_trades(rows: List[LedgerRow]) -> List[TradePair]:
    # Group Trade rows by timestamp
    by_time: Dict[datetime, List[LedgerRow]] = defaultdict(list)
    for row in rows:
        if row.raw_type == "Trade":
            by_time[row.date].append(row)

    pairs: List[TradePair] = []

    for dt, group in by_time.items():
        usd_rows    = [r for r in group if r.ticker == "USD"]
        crypto_rows = [r for r in group if r.ticker != "USD"]

        if not usd_rows or not crypto_rows:
            continue

        used_usd_indices = set()

        for cr in crypto_rows:
            matched = False
            for idx, ur in enumerate(usd_rows):
                if idx in used_usd_indices:
                    continue
                if not _sign_compatible(cr.amount, ur.amount):
                    continue

                pairs.append(TradePair(
                    date          = cr.date,
                    txid          = cr.txid,
                    ticker        = cr.ticker,
                    crypto_amount = abs(cr.amount),
                    usd_amount    = abs(ur.amount),
                    fee_usd       = abs(ur.fee),
                    direction     = _direction(cr.amount),
                ))
                used_usd_indices.add(idx)
                matched = True
                break

            if not matched:
                print(
                    f"  Warning: no USD counterpart for {cr.ticker} row "
                    f"at {cr.date} (txid {cr.txid})",
                    file=sys.stderr,
                )

    pairs.sort(key=lambda p: p.date)
    return pairs

