"""
tests/test_kraken_fifo_tax_engine.py
==================
Unit tests for the Kraken FIFO tax engine and pairing logic.
Run with:  python -m pytest tests/ -v
"""

import sys
from collections import deque
from datetime import datetime
from decimal import Decimal
from pathlib import Path

# Allow running tests from the repo root without installing the package
sys.path.insert(0, str(Path(__file__).parent.parent))

from kraken_fifo_tax_engine.models   import LedgerRow, TradePair
from kraken_fifo_tax_engine.pairing  import pair_trades
from kraken_fifo_tax_engine.fifo     import run_fifo

"""Helper functions to create ISO datetime data."""
def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)

"""Helper functions to create test data rows"""
def _row(date, ticker, amount, fee=0, raw_type="Trade", txid="TX"):
    asset = "US Dollar" if ticker == "USD" else ticker
    return LedgerRow(
        date=_dt(date), txid=txid, wallet="Spot",
        asset=asset, ticker=ticker,
        amount=Decimal(str(amount)),
        fee=Decimal(str(fee)),
        balance=Decimal("0"),
        raw_type=raw_type,
    )

"""Helper function to create paired trades for testing."""
def _pair(date, ticker, crypto_amount, usd_amount, fee_usd, direction, txid="TX"):
    return TradePair(
        date=_dt(date), txid=txid, ticker=ticker,
        crypto_amount=Decimal(str(crypto_amount)),
        usd_amount=Decimal(str(usd_amount)),
        fee_usd=Decimal(str(fee_usd)),
        direction=direction,
    )

class TestPairTrades:

    def test_simple_buy(self):
        rows = [
            _row("2025-01-01 10:00:00", "BTC",  1.0,   buy_fee := 10, txid="A"),
            _row("2025-01-01 10:00:00", "USD", -1010.0, 10,            txid="B"),
        ]
        pairs = pair_trades(rows)
        assert len(pairs) == 1
        p = pairs[0]
        assert p.direction == "buy"
        assert p.ticker == "BTC"
        assert p.crypto_amount == Decimal("1.0")
        assert p.usd_amount == Decimal("1010.0")
        assert p.fee_usd == Decimal("10")

    def test_simple_sell(self):
        rows = [
            _row("2025-01-02 10:00:00", "BTC", -0.5,  0,  txid="C"),
            _row("2025-01-02 10:00:00", "USD",  600.0, 6,  txid="D"),
        ]
        pairs = pair_trades(rows)
        assert len(pairs) == 1
        p = pairs[0]
        assert p.direction == "sell"
        assert p.crypto_amount == Decimal("0.5")
        assert p.usd_amount == Decimal("600.0")
        assert p.fee_usd == Decimal("6")

    def test_ignores_non_trade_rows(self):
        rows = [
            _row("2025-01-01 12:00:00", "USD", 900, 0, raw_type="Deposit"),
        ]
        pairs = pair_trades(rows)
        assert pairs == []

    def test_multiple_pairs_same_timestamp(self):
        """Two buy events at the same second (different tickers) should both pair."""
        rows = [
            _row("2025-01-03 09:00:00", "BTC",   1.0,  10, txid="E"),
            _row("2025-01-03 09:00:00", "USD", -510.0,  10, txid="F"),
            _row("2025-01-03 09:00:00", "ADA",  500.0,   0, txid="G"),
            _row("2025-01-03 09:00:00", "USD", -300.0,   3, txid="H"),
        ]
        pairs = pair_trades(rows)
        tickers = {p.ticker for p in pairs}
        assert "BTC" in tickers
        assert "ADA" in tickers

class TestRunFifo:

    def test_simple_gain(self):
        """Buy 1 BTC for $1000 (+$10 fee), sell for $1500 (-$15 fee)."""
        pairs = [
            _pair("2025-01-01 10:00:00", "BTC", 1, 1000, 10, "buy",  "BUY1"),
            _pair("2025-01-02 10:00:00", "BTC", 1, 1500, 15, "sell", "SELL1"),
        ]
        disposals, open_lots = run_fifo(pairs)

        assert len(disposals) == 1
        d = disposals[0]
        assert d.cost_basis == Decimal("1010")   # 1000 + 10 fee
        assert d.proceeds   == Decimal("1485")   # 1500 - 15 fee
        assert d.gain_loss  == Decimal("475")    # 1485 - 1010
        assert not open_lots.get("BTC")

    def test_simple_loss(self):
        """Buy 1 BTC for $2000, sell for $1800."""
        pairs = [
            _pair("2025-01-01 10:00:00", "BTC", 1, 2000, 0, "buy",  "BUY2"),
            _pair("2025-01-02 10:00:00", "BTC", 1, 1800, 0, "sell", "SELL2"),
        ]
        disposals, _ = run_fifo(pairs)
        assert disposals[0].gain_loss == Decimal("-200")

    def test_partial_lot(self):
        """Buy 2 BTC, sell 1 — half the lot remains open."""
        pairs = [
            _pair("2025-01-01 10:00:00", "BTC", 2, 2000, 0, "buy",  "BUY3"),
            _pair("2025-01-02 10:00:00", "BTC", 1, 1200, 0, "sell", "SELL3"),
        ]
        disposals, open_lots = run_fifo(pairs)

        assert len(disposals) == 1
        assert disposals[0].units_sold == Decimal("1")
        assert disposals[0].cost_basis == Decimal("1000")  # half of 2000

        remaining = open_lots["BTC"]
        assert len(remaining) == 1
        assert remaining[0].units == Decimal("1")

    def test_fifo_order(self):
        """Older (cheaper) lot is consumed first."""
        pairs = [
            _pair("2025-01-01 10:00:00", "BTC", 1, 1000, 0, "buy",  "OLD"),
            _pair("2025-01-02 10:00:00", "BTC", 1, 2000, 0, "buy",  "NEW"),
            _pair("2025-01-03 10:00:00", "BTC", 1, 1500, 0, "sell", "SELL"),
        ]
        disposals, open_lots = run_fifo(pairs)

        assert len(disposals) == 1
        assert disposals[0].buy_txid == "OLD"       # oldest lot first
        assert disposals[0].cost_basis == Decimal("1000")

        remaining = open_lots["BTC"]
        assert remaining[0].txid == "NEW"           # newer lot still open

    def test_multiple_lots_consumed(self):
        """Selling more than one lot splits across lots correctly."""
        pairs = [
            _pair("2025-01-01 10:00:00", "BTC", 1, 1000, 0, "buy",  "L1"),
            _pair("2025-01-02 10:00:00", "BTC", 1, 1500, 0, "buy",  "L2"),
            _pair("2025-01-03 10:00:00", "BTC", 2, 4000, 0, "sell", "S1"),
        ]
        disposals, open_lots = run_fifo(pairs)

        assert len(disposals) == 2
        assert disposals[0].buy_txid == "L1"
        assert disposals[1].buy_txid == "L2"

        total_proceeds = sum(d.proceeds for d in disposals)
        assert total_proceeds == Decimal("4000")

        assert not open_lots.get("BTC")

    def test_no_lots_warning(self, capsys):
        """Selling without any open lots emits a warning and no disposal."""
        pairs = [
            _pair("2025-01-01 10:00:00", "BTC", 1, 500, 0, "sell", "PHANTOM"),
        ]
        disposals, _ = run_fifo(pairs)
        assert disposals == []
        captured = capsys.readouterr()
        assert "without a matching buy lot" in captured.err

class TestIntegration:

    def test_sample_ledger(self):
        """Full pipeline smoke test against the bundled sample data."""
        from kraken_fifo_tax_engine.parsers import parse_pdf_text

        sample_path = Path(__file__).parent.parent / "data" / "sample_ledger.txt"
        text = sample_path.read_text(encoding="utf-8")
        rows = parse_pdf_text(text)
        assert len(rows) > 100, "Expected > 100 rows from sample ledger"

        pairs = pair_trades(rows)
        assert len(pairs) > 0

        disposals, open_lots = run_fifo(pairs)
        assert len(disposals) > 0

        # Net gain/loss is finite and non-zero
        net = sum(d.gain_loss for d in disposals)
        assert net != Decimal("0")

        # All open positions have positive units
        for ticker, lots in open_lots.items():
            for lot in lots:
                assert lot.units > 0, f"Non-positive units in open lot for {ticker}"

