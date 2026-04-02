from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.connectors.http import persist_raw_snapshot


def fetch_market_prices(
    symbol: str,
    start_date: str,
    end_date: str,
    raw_data_dir: Path,
) -> dict[str, Any]:
    payload = {
        "symbol": symbol,
        "start_date": start_date,
        "end_date": end_date,
        "note": "Add provider-specific adapter (Stooq/yfinance) for production ingestion.",
    }
    output_path = raw_data_dir / "market" / f"{symbol}_{start_date}_{end_date}.json"
    persist_raw_snapshot(output_path, payload)
    return {
        "source": "market",
        "series_id": symbol,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "raw_path": str(output_path),
        "payload": payload,
    }

