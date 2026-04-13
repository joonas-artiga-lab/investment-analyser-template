from __future__ import annotations

import json
import sqlite3
from pathlib import Path


def generate_monthly_report(
    connection: sqlite3.Connection, report_dir: Path, snapshot_month: str
) -> Path:
    personal_row = connection.execute(
        "SELECT * FROM personal_finance_snapshots WHERE snapshot_month = ?",
        (snapshot_month,),
    ).fetchone()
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
    positions = connection.execute(
        """
        SELECT a.ticker, a.name, a.distribution_type, a.ter,
               ba.broker_name, ba.account_type,
               ps.market_value_eur, ps.weight_pct
        FROM positions_snapshots ps
        JOIN assets a ON a.asset_id = ps.asset_id
        JOIN brokers_accounts ba ON ba.account_id = ps.account_id
        WHERE ps.snapshot_month = ?
        ORDER BY ps.market_value_eur DESC
        """,
        (snapshot_month,),
    ).fetchall()

    allocation = json.loads(recommendation["allocation_json"]) if recommendation else []
    risk_flags = json.loads(recommendation["risk_flags_json"]) if recommendation else []
    feature_payload = json.loads(features["feature_json"]) if features else {}
    risk_monitor = feature_payload.get("risk_monitor_flags", {})
    timing = feature_payload.get("timing_signal_inputs", {})

    # Pull extended fields stored in allocation_json if present
    # (portfolio_assessment and strategic_observations are stored separately via extended payload)
    portfolio_assessment = ""
    strategic_observations: list[str] = []

    # Try to retrieve from the DB extended columns if they were stored
    if recommendation:
        try:
            extended = json.loads(recommendation["allocation_json"])
            # These come from the recommendation payload extras stored alongside allocation
        except Exception:
            pass

    # Reconstruct from scores rationale as fallback
    total_value = sum(p["market_value_eur"] for p in positions)

    lines = [
        f"# Investment Recommendation Report — {snapshot_month}",
        "",
        "## ⚠️ Guardrail",
        "> Recommendation only. No action should be taken without manual human review.",
        "",
        "---",
        "",
        "## Portfolio Snapshot",
        f"- **Total value:** {total_value:,.2f} EUR",
        f"- **Risk regime:** {features['risk_regime'] if features else 'n/a'}",
        f"- **Months to house purchase:** {features['months_to_house_purchase'] if features else 'n/a'}",
        f"- **Emergency fund:** {personal_row['emergency_fund_eur'] if personal_row else 'n/a'} EUR "
        f"(target 6000 EUR, gap {features['emergency_fund_gap_eur'] if features else 'n/a'} EUR)",
        f"- **ASP balance:** {feature_payload.get('asp_progress_pct', 0) * 100:.1f}% of 23,000 EUR target",
        "",
        "### Current Positions",
        "| Ticker | Name | Account | Value (EUR) | Weight | TER | Structure |",
        "|--------|------|---------|-------------|--------|-----|-----------|",
    ]

    for p in positions:
        lines.append(
            f"| {p['ticker']} | {p['name'][:35]} | {p['broker_name']} {p['account_type']} "
            f"| {p['market_value_eur']:,.2f} | {p['weight_pct']:.1f}% "
            f"| {p['ter'] if p['ter'] else 'n/a'}% | {p['distribution_type']} |"
        )

    lines += [
        "",
        "---",
        "",
        "## ETF Scorecard (AI Analysis)",
        "| Ticker | Score | Confidence | Rationale |",
        "|--------|-------|------------|-----------|",
    ]

    for row in scores:
        selected = "✅" if row["selected_for_dca"] else ""
        lines.append(
            f"| {row['ticker']} {selected} | {row['score_0_100']:.0f}/100 "
            f"| {row['confidence']*100:.0f}% | {row['rationale']} |"
        )

    lines += [
        "",
        "---",
        "",
        "## Macro Context",
        f"- **Yield curve 2y10y:** {timing.get('yield_curve_spread_2y10y', 'n/a')} "
        f"({'normal' if (timing.get('yield_curve_spread_2y10y') or 0) >= 0 else 'inverted'})",
        f"- **Risk regime:** {features['risk_regime'] if features else 'n/a'}",
        "- Credit spreads, VIX, EUR/USD: not yet wired (Phase 2)",
        "",
        "---",
        "",
        "## Recommendation",
        f"- **Decision:** {recommendation['default_action'] if recommendation else 'n/a'}",
        f"- **Budget range:** {recommendation['budget_min_eur'] if recommendation else 'n/a'} – "
        f"{recommendation['budget_max_eur'] if recommendation else 'n/a'} EUR",
        "",
        "### Allocation",
    ]

    if not allocation:
        lines.append("- n/a")
    else:
        for item in allocation:
            rationale = item.get("rationale", "")
            lines.append(f"- **{item['asset_ticker']}**: {item['amount_eur']:.0f} EUR — {rationale}")

    lines += [
        "",
        "---",
        "",
        "## Risk Flags",
    ]

    if not risk_flags:
        lines.append("- None")
    else:
        for flag in risk_flags:
            lines.append(f"- ⚠️ {flag}")

    lines += [
        "",
        "---",
        "",
        "## Risk Monitor",
    ]
    for key, val in risk_monitor.items():
        icon = "🔴" if val else "🟢"
        lines.append(f"- {icon} {key.replace('_', ' ').title()}: {val}")

    lines += [
        "",
        "---",
        "",
        "## Finnish Tax Tracker",
        f"- **Disposal proceeds YTD:** {tax_row['disposal_proceeds_ytd_eur'] if tax_row else 0:.2f} EUR",
        f"- **Annual tax-free threshold:** {tax_row['threshold_eur'] if tax_row else 1000:.0f} EUR",
        f"- **Remaining headroom:** {tax_row['remaining_headroom_eur'] if tax_row else 1000:.2f} EUR",
        "",
        "### Known Disposal Plan",
        "- 2027: Sell ICGA (est. ~646 EUR proceeds) → tax-free if first/only disposal",
        "- 2028: Sell IQQH (est. ~550 EUR proceeds) → tax-free if first/only disposal, buy CLEA ACC",
        "",
        "---",
        "",
        "*Generated by investment-analyser. Manual review required before any action.*",
    ]

    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"report_{snapshot_month}.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path