# Investment Analyser

A personal investment analysis system for Finnish retail investors.
Generates monthly portfolio recommendations using Claude AI.

## Setup

1. Clone the repo
2. Create virtual environment:
```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -e ".[dev]"
```
3. Copy `.env.example` to `.env` and fill in your API keys:
```
   FRED_API_KEY=your_fred_key
   ANTHROPIC_API_KEY=your_anthropic_key
```
4. Edit `src/app/cli.py` — replace the seed data in
   `_seed_assets_and_accounts` with your actual portfolio
5. Edit `data/inputs/` CSV files with your real data
6. Run:
```bash
   python -m src.app.cli run-monthly --month YYYY-MM \
     --start-date YYYY-MM-01 --end-date YYYY-MM-28
```

## Data you need to provide

| File | What to put in it |
|------|-------------------|
| `data/inputs/personal_finance_snapshots.csv` | Monthly income, expenses, emergency fund, ASP balance |
| `data/inputs/positions_snapshots.csv` | Your current holdings with values |
| `data/inputs/transactions.csv` | Buy/sell transactions |

## Finnish tax rules built in
- 1000 EUR annual disposal threshold
- OST account deferral logic
- ACC vs DIST structure scoring
- Capital gains at 30%

## Requirements
- Python 3.11+
- FRED API key (free at fred.stlouisfed.org)
- Anthropic API key (console.anthropic.com)
