# Investment Analyser

Local-first monthly investment analysis tool (recommendation-only, no autonomous trades).

## Environment setup

```bash
cd "/Users/joonasartiga/Desktop/Cursor AI/Investment Analyser/investment-analyser"
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install ".[dev]"
```

## Run

```bash
python -m src.app.cli healthcheck
python -m src.app.cli run-monthly --month 2026-04 --start-date 2026-04-01 --end-date 2026-04-30
```

Report output: `data/reports/report_YYYY-MM.md`

## Notes

- Keep secrets in `.env` only.
- `CONSIDER_TAX_THRESHOLD_IN_SCORING=false` keeps tax threshold as awareness-only.
- If you install Python 3.11+ later, recreate `.venv` with it for best compatibility.
