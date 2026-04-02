from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.connectors.http import HTTPClient, persist_raw_snapshot

ECB_URL = "https://data-api.ecb.europa.eu/service/data"


def fetch_ecb_series(
    dataset: str,
    series_key: str,
    start_period: str,
    end_period: str,
    raw_data_dir: Path,
    http_client: Optional[HTTPClient] = None,
) -> dict[str, Any]:
    client = http_client or HTTPClient()
    url = f"{ECB_URL}/{dataset}/{series_key}"
    payload = client.get_json(
        url,
        params={
            "startPeriod": start_period,
            "endPeriod": end_period,
            "format": "jsondata",
        },
    )
    output_path = raw_data_dir / "ecb" / f"{dataset}_{series_key}_{start_period}_{end_period}.json"
    persist_raw_snapshot(output_path, payload)
    return {
        "source": "ecb",
        "series_id": series_key,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "raw_path": str(output_path),
        "payload": payload,
    }

