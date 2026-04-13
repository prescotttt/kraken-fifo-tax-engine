# kraken-fifo-tax-engine
Parses Kraken ledger and calculates FIFO gains for taxes

## Description

This tool reads Kraken CSV exports or plain-text data extracted from Kraken ledger and processes each transaction to trading activity. Every sell transaction is matched to the exact buy lots using FIFO ordering, and calculates cost basis, proceeds, and gain or loss for each individual lot slice. The system properly handles partial lot consumption as well as sells that span multiple buy lots. Finally, it generates a formatted report in the console and can optionally export the results to a CSV file for recordkeeping.

## Calculations

| Field | Calculation |
|-------|-------------|
| **Cost basis** | `(buy_price × units) + buy_fee`, pro-rated per unit |
| **Proceeds** | `usd_received − sell_fee`, pro-rated to each lot slice |
| **Gain / Loss** | `proceeds − cost_basis` |

## Usage

### CLI

```bash
# Install requirements
pip install -r requirements.txt

# Use your own Kraken CSV export
python main.py path/to/ledger.csv

# Save results to a CSV file
python main.py path/to/ledger.csv --output gains.csv

# Or run as a module
python -m kraken_fifo_tax_engine path/to/ledger.csv -o gains.csv
```

### As a library

```python
from kraken_fifo_tax_engine import parse_csv, pair_trades, run_fifo, print_report

rows      = parse_csv("ledger.csv")
pairs     = pair_trades(rows)
disposals, open_lots = run_fifo(pairs)
print_report(disposals, open_lots)
```

## Running the tests

```bash
python -m pytest tests/ -v
```

## Input formats

### Kraken CSV export

Download from **Kraken → History → Export → Ledgers**.
The calculator auto-detects column positions from the header row.

### Kraken PDF (plain text)

Copy the text out of the PDF ledger (or use a tool like `pdftotext`).
Each line must follow the Kraken PDF column order:

```
Date  Time  Type  Wallet  [Asset words…]  Ticker  Amount  AmtUnit  Fee  FeeUnit  Balance  BalUnit  TxID
```

## Notes on unmatched sells

Assets received via **Deposit** (not purchased on Kraken) have no USD
cost basis in the ledger.  The calculator will warn about these and skip
them.  Record their fair-market value at time of receipt separately for
accurate tax reporting.

## Disclaimer

This tool is provided for informational purposes only and does not
constitute tax advice.  Consult a qualified tax professional before
filing.
