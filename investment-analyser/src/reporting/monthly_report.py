from __future__ import annotations

import json
import sqlite3
from pathlib import Path


def generate_monthly_report(connection: sqlite3.Connection, report_dir: Path, snapshot_month: str) -> Path:
    recommendation = connection.execute(
        "SELECT * FROM recommendations_monthly WHERE snapshot_month = ?",
        (snapshot_month,),
    ).fetchone()
    features = connection.execute(
        "SELECT * FROM derived_features_monthly WHERE snapshot_month = ?",
        (snapshot_month,),
    ).fetchone()
    tax_row = connection.execute(
        "SELECT * FROM tax_tracker_ytd WHERE tax_year = ?",
        (int(snapshot_month.split("-")[0]),),
    ).fetchone()
    scores = connection.execute(
        """
        SELECT a.ticker, s.score_0_100, s.rationale, s.confidence, s.selected_for_dca
        FROM asset_scores_monthly s
        JOIN assets a ON a.asset_id = s.asset_id
        WHERE s.snapshot_month = ?
        ORDER BY s.score_0_100 DESC
        """,
        (snapshot_month,),
    ).fetchall()

    allocation = json.loads(recommendation["allocation_json"]) if recommendation else []
    risk_flags = json.loads(recommendation["risk_flags_json"]) if recommendation else []
    feature_payload = json.loads(features["feature_json"]) if features else {}
    allocation_inputs = feature_payload.get("allocation_model_inputs", {})
    timing_inputs = feature_payload.get("timing_signal_inputs", {})
    risk_monitor = feature_payload.get("risk_monitor_flags", {})

    lines = [
        f"# Investment Recommendation Report - {snapshot_month}",
        "",
        "## Guardrail",
        "- Recommendation only. Manual review required before any action.",
        "",
        "## Portfolio Snapshot",
        f"- Risk regime: {features['risk_regime'] if features else 'n/a'}",
        f"- Months to house purchase: {features['months_to_house_purchase'] if features else 'n/a'}",
        f"- Emergency fund gap EUR: {features['emergency_fund_gap_eur'] if features else 'n/a'}",
        "",
        "## ETF Scorecard",
    ]
    if not scores:
        lines.append("- No scored assets yet.")
    else:
        for row in scores:
            lines.append(
                f"- {row['ticker']}: {row['score_0_100']:.1f}/100 (confidence {row['confidence']:.2f})"
            )

    lines += [
        "",
        "## Allocation Model Inputs (Structural)",
        f"- CAPE signals: {allocation_inputs.get('cape_by_region', {})}",
        f"- Equity risk premium: {allocation_inputs.get('equity_risk_premium', {})}",
        f"- Personal horizon: {allocation_inputs.get('personal_horizon', {})}",
        "",
        "## Timing Signals (Advisory)",
        f"- Yield curve 2y10y: {timing_inputs.get('yield_curve_spread_2y10y', 'n/a')}",
        f"- Credit spreads: {timing_inputs.get('credit_spreads_hy_oas', 'pending')}",
        f"- VIX/VSTOXX: {timing_inputs.get('vix_or_vstoxx', 'pending')}",
        f"- EUR/USD: {timing_inputs.get('eurusd', 'pending')}",
        f"- Timing interpretation: {timing_inputs.get('timing_guidance', 'n/a')}",
        "",
        "## Risk Monitor Flags",
        f"- Flags: {risk_monitor}",
        "",
        "## Recommendation",
        f"- Default decision: {recommendation['default_action'] if recommendation else 'n/a'}",
        "- Recommended allocation:",
    ]
    if not allocation:
        lines.append("- n/a")
    else:
        for item in allocation:
            lines.append(f"- {item['asset_ticker']}: {item['amount_eur']} EUR")

    lines += [
        "",
        "## Risk Flags",
    ]
    if not risk_flags:
        lines.append("- None")
    else:
        for risk in risk_flags:
            lines.append(f"- {risk}")

    lines += [
        "",
        "## Finnish Tax Tracker",
        f"- Disposal proceeds YTD EUR: {tax_row['disposal_proceeds_ytd_eur'] if tax_row else 0}",
        f"- Tax-free threshold EUR: {tax_row['threshold_eur'] if tax_row else 1000}",
        f"- Remaining headroom EUR: {tax_row['remaining_headroom_eur'] if tax_row else 1000}",
        "- Scoring use: awareness only by default once threshold is crossed.",
    ]

    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"report_{snapshot_month}.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path

