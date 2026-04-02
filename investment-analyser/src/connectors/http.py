from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

import requests


class HTTPClient:
    def __init__(self, timeout_seconds: int = 30) -> None:
        self.timeout_seconds = timeout_seconds

    def get_json(self, url: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        response = requests.get(url, params=params, timeout=self.timeout_seconds)
        response.raise_for_status()
        return response.json()


def persist_raw_snapshot(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

