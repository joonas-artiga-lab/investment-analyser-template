from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.connectors.http import persist_raw_snapshot

DAMODARAN_ERP_URL = "https://www.stern.nyu.edu/~adamodar/pc/datasets/histimpl.xls"


def fetch_damodaran_erp(
    raw_data_dir: Path,
) -> dict[str, Any]:
    # Damodaran provides ERP mostly as files; for MVP we store source metadata.
    payload: dict[str, Any] = {
        "source_url": DAMODARAN_ERP_URL,
        "note": "Download file manually or implement spreadsheet parser in next iteration.",
    }
    output_path = raw_data_dir / "damodaran" / "erp_metadata.json"
    persist_raw_snapshot(output_path, payload)
    return {
        "source": "damodaran",
        "series_id": "implied_erp",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "raw_path": str(output_path),
        "payload": payload,
    }

