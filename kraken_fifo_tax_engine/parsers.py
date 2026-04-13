"""
kraken_fifo_tax_engine.parsers
===================
Functions to read Kraken ledger data from a CSV export or raw PDF text.

Both return a list of LedgerRow objects sorted by date ascending.
"""

import csv
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional

from .models import LedgerRow


# Maps our canonical field names to the possible column headers Kraken uses.
_KNOWN_HEADERS: Dict[str, List[str]] = {
    "date":    ["date", "datetime", "time"],
    "txid":    ["txid", "id", "refid"],
    "type":    ["type"],
    "wallet":  ["wallet", "subtype"],
    "asset":   ["asset", "name", "currency"],
    "ticker":  ["ticker", "symbol"],
    "amount":  ["amount", "value"],
    "fee":     ["fee"],
    "balance": ["balance"],
}


def _find_col(headers: List[str], candidates: List[str]) -> Optional[int]:
    """Return the index of the first header that matches any candidate."""
    for i, h in enumerate(headers):
        if h.strip().lower() in candidates:
            return i
    return None


def _parse_decimal(raw: str) -> Decimal:
    cleaned = raw.strip().replace(",", "") or "0"
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return Decimal("0")


def _parse_date(raw: str) -> datetime:
    raw = raw.strip()
    try:
        return datetime.fromisoformat(raw.replace(" ", "T"))
    except ValueError:
        return datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S")


def parse_csv(path: str) -> List[LedgerRow]:
    """
    Parse a Kraken ledger CSV export into LedgerRow objects.

    Kraken's CSV columns (may vary slightly between exports):
      txid, refid, time, type, subtype, aclass, asset, amount, fee, balance
    """
    rows: List[LedgerRow] = []

    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        raw_headers = next(reader)
        headers = [h.strip().lower() for h in raw_headers]
        col = {k: _find_col(headers, v) for k, v in _KNOWN_HEADERS.items()}

        # Kraken standard CSV has no separate "ticker" column – asset IS the ticker
        if col["ticker"] is None:
            col["ticker"] = col["asset"]

        for lineno, row in enumerate(reader, start=2):
            if not any(row):
                continue
            try:
                raw_type = row[col["type"]].strip() if col["type"] is not None else "Trade"
                date     = _parse_date(row[col["date"]]) if col["date"] is not None else datetime.min
                txid     = row[col["txid"]].strip()    if col["txid"]   is not None else ""
                wallet   = row[col["wallet"]].strip()  if col["wallet"] is not None else ""
                asset    = row[col["asset"]].strip()   if col["asset"]  is not None else ""
                ticker   = row[col["ticker"]].strip()  if col["ticker"] is not None else asset
                amount   = _parse_decimal(row[col["amount"]])  if col["amount"]  is not None else Decimal("0")
                fee      = _parse_decimal(row[col["fee"]])     if col["fee"]     is not None else Decimal("0")
                balance  = _parse_decimal(row[col["balance"]]) if col["balance"] is not None else Decimal("0")

                rows.append(LedgerRow(date, txid, wallet, asset, ticker,
                                      amount, fee, balance, raw_type))
            except Exception as exc:
                print(f"  Warning: skipping CSV line {lineno}: {exc}", file=sys.stderr)

    rows.sort(key=lambda r: r.date)
    return rows


def parse_pdf_text(text: str) -> List[LedgerRow]:
    """
    Parse the whitespace-delimited text extracted from a Kraken PDF ledger.

    Expected column order (left → right):
      Date  Time  Type  Wallet  [Asset words...]  Ticker  Amount  AmtUnit
      Fee  FeeUnit  Balance  BalUnit  TxID

    The Asset field is multi-word (e.g. "US Dollar", "Official Trump"),
    so we anchor on the fixed-position tail of each line and infer the
    asset words from whatever remains in the middle.
    """
    rows: List[LedgerRow] = []

    for line in text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        if line.lower().startswith("date") and "type" in line.lower():
            continue  # skip header rows

        parts = line.split()
        # Minimum token count:
        #   date(1) time(1) type(1) wallet(1) ticker(1) amount(1) amtunit(1)
        #   fee(1) feeunit(1) balance(1) balunit(1) txid(1)  = 12, plus ≥1 asset word
        if len(parts) < 12:
            continue

        try:
            date     = datetime.strptime(parts[0] + " " + parts[1], "%Y-%m-%d %H:%M:%S")
            raw_type = parts[2]
            wallet   = parts[3]

            # Tail is fixed (reading right-to-left from end):
            # [-1]=txid  [-2]=balunit  [-3]=balance  [-4]=feeunit
            # [-5]=fee   [-6]=amtunit  [-7]=amount   [-8]=ticker
            txid     = parts[-1]
            balance  = Decimal(parts[-3])
            fee      = Decimal(parts[-5])
            amount   = Decimal(parts[-7])
            ticker   = parts[-8]

            # Asset name = everything between wallet and ticker columns
            asset = " ".join(parts[4: len(parts) - 8]) or ticker

            rows.append(LedgerRow(date, txid, wallet, asset, ticker,
                                  amount, fee, balance, raw_type))
        except Exception:
            continue  # malformed line – silently skip

    rows.sort(key=lambda r: r.date)
    return rows

