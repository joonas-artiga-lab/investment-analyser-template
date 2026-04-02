from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Optional

from src.app.settings import AppSettings
from src.connectors.damodaran import fetch_damodaran_erp
from src.connectors.ecb import fetch_ecb_series
from src.connectors.fred import fetch_fred_series
from src.connectors.market import fetch_market_prices


def _insert_ingestion_run(
    connection: sqlite3.Connection,
    source: str,
    status: str,
    records_ingested: int,
    error_text: Optional[str] = None,
) -> None:
    connection.execute(
        """
        INSERT INTO ingestion_runs (
            run_id, run_timestamp, source, status, records_ingested, error_text
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            datetime.now(timezone.utc).isoformat(),
            source,
            status,
            records_ingested,
            error_text,
        ),
    )
    connection.commit()


def _insert_macro_observations_from_fred(
    connection: sqlite3.Connection, series_key: str, payload: dict
) -> int:
    observations = payload.get("observations", [])
    inserted = 0
    for obs in observations:
        if obs.get("value") in (None, "."):
            continue
        connection.execute(
            """
            INSERT OR REPLACE INTO macro_observations (
                date, series_key, value, source, asof_timestamp
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                obs["date"],
                series_key,
                float(obs["value"]),
                "fred",
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        inserted += 1
    connection.commit()
    return inserted


def _insert_macro_observations_from_ecb(
    connection: sqlite3.Connection, series_key: str, payload: dict
) -> int:
    # MVP parser: stores metadata count only if detailed parsing changes.
    connection.execute(
        """
        INSERT OR REPLACE INTO macro_observations (
            date, series_key, value, source, asof_timestamp
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (
            datetime.now(timezone.utc).date().isoformat(),
            series_key,
            0.0,
            "ecb",
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    connection.commit()
    return 1


def run_monthly_ingestion(
    connection: sqlite3.Connection,
    settings: AppSettings,
    month_start: str,
    month_end: str,
) -> None:
    sources = [
        ("fred", lambda: fetch_fred_series("T10Y2Y", settings.fred_api_key, month_start, month_end, settings.raw_data_dir)),
        ("ecb", lambda: fetch_ecb_series("FM", "D.U2.EUR.4F.KR.MRR_FR.LEV", month_start, month_end, settings.raw_data_dir)),
        ("damodaran", lambda: fetch_damodaran_erp(settings.raw_data_dir)),
        ("market", lambda: fetch_market_prices("spy.us", month_start, month_end, settings.raw_data_dir)),
    ]
    for source_name, fetcher in sources:
        try:
            result = fetcher()
            payload = result["payload"]
            if source_name == "fred":
                records = _insert_macro_observations_from_fred(connection, "T10Y2Y", payload)
            elif source_name == "ecb":
                records = _insert_macro_observations_from_ecb(connection, "ECB_MRR", payload)
            elif source_name == "damodaran":
                records = 0
            else:
                records = 0
            _insert_ingestion_run(connection, source_name, "success", records)
        except Exception as exc:  # noqa: BLE001
            _insert_ingestion_run(connection, source_name, "failed", 0, str(exc))

