"""
kraken_fifo_tax_engine.models
==================
Core data classes shared across the pipeline.
"""

from datetime import datetime
from decimal import Decimal
from dataclasses import dataclass, field


@dataclass
class LedgerRow:
    """One row from the Kraken ledger export."""
    date:     datetime
    txid:     str
    wallet:   str
    asset:    str       # Human-readable name, e.g. "US Dollar", "Cardano"
    ticker:   str       # Symbol, e.g. "USD", "ADA"
    amount:   Decimal
    fee:      Decimal
    balance:  Decimal
    raw_type: str       # "Trade" | "Deposit" | "Withdrawal"


@dataclass
class TradePair:
    """
    A matched crypto/USD pair extracted from the ledger,
    representing a single buy or sell event.
    """
    date:          datetime
    txid:          str
    ticker:        str
    crypto_amount: Decimal   # always positive
    usd_amount:    Decimal   # always positive (absolute value)
    fee_usd:       Decimal   # always positive (absolute value)
    direction:     str       # "buy" | "sell"


@dataclass
class FIFOLot:
    """A tax lot: a parcel of units purchased at a specific cost."""
    date:          datetime
    txid:          str
    units:         Decimal
    cost_per_unit: Decimal   # includes pro-rated buy fee
    fee_per_unit:  Decimal


@dataclass
class DisposalRecord:
    """
    One FIFO-matched disposal: the slice of a sell that consumed
    all or part of a specific buy lot.
    """
    sell_date:  datetime
    ticker:     str
    units_sold: Decimal
    proceeds:   Decimal    # sell proceeds minus sell fee, pro-rated to this slice
    cost_basis: Decimal    # cost_per_unit × units_sold (includes buy fee)
    gain_loss:  Decimal    # proceeds - cost_basis
    buy_date:   datetime
    buy_txid:   str
    sell_txid:  str

