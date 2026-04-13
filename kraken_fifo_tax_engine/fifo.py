"""
kraken_fifo_tax_engine.fifo
================
FIFO (First In, First Out) cost-basis engine.

For each sell TradePair we consume the oldest buy lots first,
emitting one DisposalRecord per lot slice consumed.

Accounting rules
----------------
  Cost basis  = cost_per_unit × units_consumed
                where cost_per_unit = (usd_paid + buy_fee) / units_bought

  Proceeds    = (usd_received - sell_fee) × (slice / total_units_sold)

  Gain / Loss = Proceeds - Cost Basis
"""

import sys
from collections import defaultdict, deque
from decimal import Decimal
from typing import Dict, List, Tuple

from .models import DisposalRecord, FIFOLot, TradePair

# Dust threshold: ignore unmatched remainders smaller than this
_DUST = Decimal("1e-8")


def _make_lot(pair: TradePair) -> FIFOLot:
    """Build a FIFOLot from a buy TradePair."""
    cost_per_unit = (pair.usd_amount + pair.fee_usd) / pair.crypto_amount
    fee_per_unit  = pair.fee_usd / pair.crypto_amount
    return FIFOLot(
        date          = pair.date,
        txid          = pair.txid,
        units         = pair.crypto_amount,
        cost_per_unit = cost_per_unit,
        fee_per_unit  = fee_per_unit,
    )


def _consume_lots(
    ticker:         str,
    sell_date:      object,
    sell_txid:      str,
    units_to_sell:  Decimal,
    proceeds_total: Decimal,
    lots:           deque,
) -> List[DisposalRecord]:
    """
    Drain lots FIFO until units_to_sell is satisfied.
    Returns the list of DisposalRecord slices produced.
    """
    disposals: List[DisposalRecord] = []
    units_remaining = units_to_sell

    while units_remaining > _DUST and lots:
        lot = lots[0]
        consumed = min(lot.units, units_remaining)

        # Pro-rate proceeds to this slice
        proceeds   = (proceeds_total / units_to_sell) * consumed
        cost_basis = lot.cost_per_unit * consumed
        gain_loss  = proceeds - cost_basis

        disposals.append(DisposalRecord(
            sell_date  = sell_date,
            ticker     = ticker,
            units_sold = consumed,
            proceeds   = proceeds,
            cost_basis = cost_basis,
            gain_loss  = gain_loss,
            buy_date   = lot.date,
            buy_txid   = lot.txid,
            sell_txid  = sell_txid,
        ))

        lot.units      -= consumed
        units_remaining -= consumed

        if lot.units <= _DUST:
            lots.popleft()

    return disposals


def run_fifo(
    pairs: List[TradePair],
) -> Tuple[List[DisposalRecord], Dict[str, deque]]:
    """
    Process all TradePairs chronologically under FIFO accounting.

    Returns
    -------
    disposals : list of DisposalRecord (all matched sell slices)
    open_lots : dict mapping ticker → deque[FIFOLot] (unsold inventory)
    """
    open_lots: Dict[str, deque] = defaultdict(deque)
    disposals: List[DisposalRecord] = []

    for pair in pairs:
        if pair.direction == "buy":
            open_lots[pair.ticker].append(_make_lot(pair))

        else:  # sell
            proceeds_total  = pair.usd_amount - pair.fee_usd
            ticker_lots     = open_lots[pair.ticker]
            slices          = _consume_lots(
                ticker         = pair.ticker,
                sell_date      = pair.date,
                sell_txid      = pair.txid,
                units_to_sell  = pair.crypto_amount,
                proceeds_total = proceeds_total,
                lots           = ticker_lots,
            )
            disposals.extend(slices)

            # Warn if we couldn't fully match the sell
            units_matched = sum(d.units_sold for d in slices)
            units_short   = pair.crypto_amount - units_matched
            if units_short > _DUST:
                print(
                    f"  Warning: {units_short:.8f} {pair.ticker} sold without a "
                    f"matching buy lot (sell txid {pair.txid}). "
                    "Proceeds for this portion are unmatched.",
                    file=sys.stderr,
                )

    return disposals, dict(open_lots)

