from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.connectors.http import HTTPClient, persist_raw_snapshot

FRED_URL = "https://api.stlouisfed.org/fred/series/observations"


def fetch_fred_series(
    series_id: str,
    api_key: str,
    start_date: str,
    end_date: str,
    raw_data_dir: Path,
    http_client: Optional[HTTPClient] = None,
) -> dict[str, Any]:
    client = http_client or HTTPClient()
    payload = client.get_json(
        FRED_URL,
        params={
            "series_id": series_id,
            "api_key": api_key,
            "file_type": "json",
            "observation_start": start_date,
            "observation_end": end_date,
        },
    )
    output_path = raw_data_dir / "fred" / f"{series_id}_{start_date}_{end_date}.json"
    persist_raw_snapshot(output_path, payload)
    return {
        "source": "fred",
        "series_id": series_id,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "raw_path": str(output_path),
        "payload": payload,
    }

