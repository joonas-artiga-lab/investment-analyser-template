from __future__ import annotations

import csv
import sqlite3
from pathlib import Path


def _load_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def import_personal_snapshot(connection: sqlite3.Connection, input_dir: Path, snapshot_month: str) -> None:
    rows = _load_csv(input_dir / "personal_finance_snapshots.csv")
    for row in rows:
        if row["snapshot_month"] != snapshot_month:
            continue
        connection.execute(
            """
            INSERT OR REPLACE INTO personal_finance_snapshots (
                snapshot_month, net_income_eur, fixed_expenses_eur, employment_status,
                emergency_fund_eur, asp_balance_eur, house_purchase_target_month
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["snapshot_month"],
                float(row["net_income_eur"]),
                float(row["fixed_expenses_eur"]),
                row["employment_status"],
                float(row["emergency_fund_eur"]),
                float(row["asp_balance_eur"]),
                row["house_purchase_target_month"],
            ),
        )
    connection.commit()


def import_transactions(connection: sqlite3.Connection, input_dir: Path) -> None:
    rows = _load_csv(input_dir / "transactions.csv")
    for row in rows:
        connection.execute(
            """
            INSERT OR REPLACE INTO transactions (
                tx_id, date, account_id, asset_id, tx_type, units, gross_amount_eur, fees_eur, proceeds_eur
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["tx_id"],
                row["date"],
                int(row["account_id"]),
                int(row["asset_id"]),
                row["tx_type"],
                float(row["units"]),
                float(row["gross_amount_eur"]),
                float(row["fees_eur"]),
                float(row["proceeds_eur"]),
            ),
        )
    connection.commit()


def import_positions(connection: sqlite3.Connection, input_dir: Path, snapshot_month: str) -> None:
    rows = _load_csv(input_dir / "positions_snapshots.csv")
    for row in rows:
        if row["snapshot_month"] != snapshot_month:
            continue
        connection.execute(
            """
            INSERT OR REPLACE INTO positions_snapshots (
                snapshot_month, account_id, asset_id, units, market_value_eur, weight_pct
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                row["snapshot_month"],
                int(row["account_id"]),
                int(row["asset_id"]),
                float(row["units"]),
                float(row["market_value_eur"]),
                float(row["weight_pct"]),
            ),
        )
    connection.commit()

