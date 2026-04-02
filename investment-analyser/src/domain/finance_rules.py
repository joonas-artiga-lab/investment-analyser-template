from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date


FINNISH_DISPOSAL_THRESHOLD_EUR = 1000.0
EMERGENCY_FUND_TARGET_EUR = 6000.0
ASP_TARGET_EUR = 23000.0


@dataclass
class MonthlyFeatures:
    snapshot_month: str
    risk_regime: str
    curve_slope_bucket: str
    tax_headroom_eur: float
    emergency_fund_gap_eur: float
    months_to_house_purchase: int
    feature_json: str


def months_between(start_month: str, end_month: str) -> int:
    sy, sm = [int(part) for part in start_month.split("-")]
    ey, em = [int(part) for part in end_month.split("-")]
    return (ey - sy) * 12 + (em - sm)


def compute_tax_headroom(connection: sqlite3.Connection, tax_year: int) -> float:
    row = connection.execute(
        """
        SELECT COALESCE(SUM(proceeds_eur), 0) AS proceeds
        FROM transactions
        WHERE tx_type = 'SELL' AND strftime('%Y', date) = ?
        """,
        (str(tax_year),),
    ).fetchone()
    proceeds = float(row["proceeds"]) if row else 0.0
    return max(0.0, FINNISH_DISPOSAL_THRESHOLD_EUR - proceeds)


def update_tax_tracker(connection: sqlite3.Connection, tax_year: int) -> None:
    headroom = compute_tax_headroom(connection, tax_year)
    proceeds = FINNISH_DISPOSAL_THRESHOLD_EUR - headroom
    connection.execute(
        """
        INSERT OR REPLACE INTO tax_tracker_ytd (
            tax_year, disposal_proceeds_ytd_eur, threshold_eur, remaining_headroom_eur, last_updated
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (tax_year, proceeds, FINNISH_DISPOSAL_THRESHOLD_EUR, headroom, date.today().isoformat()),
    )
    connection.commit()


def derive_monthly_features(connection: sqlite3.Connection, snapshot_month: str) -> MonthlyFeatures:
    pf = connection.execute(
        "SELECT * FROM personal_finance_snapshots WHERE snapshot_month = ?",
        (snapshot_month,),
    ).fetchone()
    if not pf:
        raise ValueError(f"Missing personal finance snapshot for month {snapshot_month}")

    curve_row = connection.execute(
        """
        SELECT value
        FROM macro_observations
        WHERE series_key = 'T10Y2Y'
        ORDER BY date DESC
        LIMIT 1
        """
    ).fetchone()
    curve_value = float(curve_row["value"]) if curve_row else 0.0
    curve_bucket = "inverted" if curve_value < 0 else "normal"

    months_to_house = months_between(snapshot_month, pf["house_purchase_target_month"])
    emergency_gap = max(0.0, EMERGENCY_FUND_TARGET_EUR - float(pf["emergency_fund_eur"]))
    tax_headroom = compute_tax_headroom(connection, int(snapshot_month.split("-")[0]))
    disposal_proceeds = FINNISH_DISPOSAL_THRESHOLD_EUR - tax_headroom

    if months_to_house <= 18 or emergency_gap > 0:
        risk_regime = "capital_preservation_bias"
    else:
        risk_regime = "balanced_dca"

    fixed_expenses = float(pf["fixed_expenses_eur"])
    net_income = float(pf["net_income_eur"])
    emergency_months_cover = (float(pf["emergency_fund_eur"]) / fixed_expenses) if fixed_expenses > 0 else 0.0
    asp_progress_pct = round(float(pf["asp_balance_eur"]) / ASP_TARGET_EUR, 4)
    crossed_tax_threshold = disposal_proceeds >= FINNISH_DISPOSAL_THRESHOLD_EUR

    # Three-layer signal model: structural allocation, timing, and event-driven risk monitor.
    allocation_model_inputs = {
        "cape_by_region": {
            "us": None,
            "europe": None,
            "emerging": None,
            "note": "Placeholder until valuation_observations is fully populated.",
        },
        "equity_risk_premium": {"global_proxy": None, "source": "damodaran_pending"},
        "etf_structural": {
            "ter_tracking_difference": "use assets.ter and future tracking_difference feed",
            "holdings_overlap": "pending holdings overlap dataset",
            "factor_exposure": "pending factor dataset",
        },
        "personal_horizon": {
            "months_to_house_purchase": months_to_house,
            "asp_progress_pct": asp_progress_pct,
            "employment_status": pf["employment_status"],
        },
    }
    timing_signal_inputs = {
        "yield_curve_spread_2y10y": curve_value,
        "credit_spreads_hy_oas": None,
        "vix_or_vstoxx": None,
        "eurusd": None,
        "ecb_rate_direction": "pending",
        "timing_guidance": (
            "Timing layer is advisory for emotional discipline, not for frequent allocation changes."
        ),
    }
    risk_monitor_flags = {
        "portfolio_drift_flag": False,
        "aum_closure_risk_flag": False,
        "distribution_mismatch_flag": False,
        "emergency_fund_below_3_months_flag": emergency_months_cover < 3,
        "house_timeline_tightening_flag": months_to_house <= 18,
        "tax_threshold_crossed_flag": crossed_tax_threshold,
    }
    feature_payload = {
        "employment_status": pf["employment_status"],
        "net_income_eur": net_income,
        "fixed_expenses_eur": fixed_expenses,
        "asp_progress_pct": asp_progress_pct,
        "curve_value": curve_value,
        "disposal_proceeds_ytd_eur": disposal_proceeds,
        "allocation_model_inputs": allocation_model_inputs,
        "timing_signal_inputs": timing_signal_inputs,
        "risk_monitor_flags": risk_monitor_flags,
    }
    return MonthlyFeatures(
        snapshot_month=snapshot_month,
        risk_regime=risk_regime,
        curve_slope_bucket=curve_bucket,
        tax_headroom_eur=tax_headroom,
        emergency_fund_gap_eur=emergency_gap,
        months_to_house_purchase=months_to_house,
        feature_json=json.dumps(feature_payload),
    )

