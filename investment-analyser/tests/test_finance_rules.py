import json

from src.domain.finance_rules import derive_monthly_features, months_between
from src.storage.database import connect_db, initialize_schema


def test_three_layer_feature_payload(tmp_path) -> None:
    connection = connect_db(tmp_path / "test.db")
    initialize_schema(connection)
    connection.execute(
        """
        INSERT INTO personal_finance_snapshots (
            snapshot_month, net_income_eur, fixed_expenses_eur, employment_status,
            emergency_fund_eur, asp_balance_eur, house_purchase_target_month
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ("2026-04", 2600, 1400, "trainee", 1000, 4500, "2027-10"),
    )
    connection.execute(
        """
        INSERT INTO macro_observations (date, series_key, value, source, asof_timestamp)
        VALUES (?, ?, ?, ?, ?)
        """,
        ("2026-04-01", "T10Y2Y", -0.5, "fred", "2026-04-01T00:00:00Z"),
    )
    connection.commit()
    features = derive_monthly_features(connection, "2026-04")
    payload = json.loads(features.feature_json)
    assert "allocation_model_inputs" in payload
    assert "timing_signal_inputs" in payload
    assert "risk_monitor_flags" in payload


def test_months_between() -> None:
    assert months_between("2026-04", "2027-10") == 18

