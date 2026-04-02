from __future__ import annotations

import sqlite3

from src.domain.finance_rules import derive_monthly_features, update_tax_tracker


def run_feature_pipeline(connection: sqlite3.Connection, snapshot_month: str) -> None:
    features = derive_monthly_features(connection, snapshot_month)
    connection.execute(
        """
        INSERT OR REPLACE INTO derived_features_monthly (
            snapshot_month, risk_regime, curve_slope_bucket, tax_headroom_eur,
            emergency_fund_gap_eur, months_to_house_purchase, feature_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            features.snapshot_month,
            features.risk_regime,
            features.curve_slope_bucket,
            features.tax_headroom_eur,
            features.emergency_fund_gap_eur,
            features.months_to_house_purchase,
            features.feature_json,
        ),
    )
    connection.commit()
    update_tax_tracker(connection, int(snapshot_month.split("-")[0]))

