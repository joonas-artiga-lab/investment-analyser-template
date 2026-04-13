from __future__ import annotations

import json
import sqlite3

from src.app.settings import AppSettings
from src.scoring.service import run_scoring


def run_scoring_pipeline(
    connection: sqlite3.Connection, settings: AppSettings, snapshot_month: str
    ) -> None:
    recommendation = run_scoring(connection, settings, snapshot_month)

    for score in recommendation.asset_scores:
        asset_row = connection.execute(
            "SELECT asset_id FROM assets WHERE ticker = ?",
            (score.asset_ticker,),
        ).fetchone()
        if not asset_row:
            continue
        selected = int(
            score.asset_ticker
            in [item.asset_ticker for item in recommendation.recommended_allocation]
        )
        connection.execute(
            """
            INSERT OR REPLACE INTO asset_scores_monthly (
                snapshot_month, asset_id, score_0_100, rationale, confidence, selected_for_dca
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot_month,
                asset_row["asset_id"],
                score.score,
                score.rationale,
                score.confidence,
                selected,
            ),
        )

    # Store allocation including rationale, plus extended AI fields
    allocation_with_meta = [
        {
            "asset_ticker": row.asset_ticker,
            "amount_eur": row.amount_eur,
            "rationale": row.rationale,
        }
        for row in recommendation.recommended_allocation
    ]

    connection.execute(
        """
        INSERT OR REPLACE INTO recommendations_monthly (
            snapshot_month, default_action, budget_min_eur, budget_max_eur,
            allocation_json, risk_flags_json, review_required
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            snapshot_month,
            recommendation.default_decision,
            settings.monthly_budget_min_eur,
            settings.monthly_budget_max_eur,
            json.dumps(allocation_with_meta),
            json.dumps(recommendation.risk_flags),
            1,
        ),
    )
    connection.commit()