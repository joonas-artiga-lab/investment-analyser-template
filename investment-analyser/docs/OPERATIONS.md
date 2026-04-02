# Operations

## Monthly Run

1. Update files in `data/inputs`.
2. Activate virtual environment.
3. Run:
   - `python -m src.app.cli run-monthly --month YYYY-MM --start-date YYYY-MM-01 --end-date YYYY-MM-28`
4. Review generated report in `data/reports`.

## Manual Review Checklist

- Confirm recommendation is advisory only and no autonomous execution exists.
- Confirm disposal proceeds YTD vs 1000 EUR threshold.
- Confirm house purchase timeline and emergency fund progress are reflected.
- Confirm allocation remains concentrated to 1-2 assets unless explicitly justified.

