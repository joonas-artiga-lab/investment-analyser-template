from __future__ import annotations

import json
import sqlite3
import re

from anthropic import Anthropic

from src.app.settings import AppSettings
from src.models.contracts import RecommendationPayload
from src.scoring.guardrails import apply_guardrails


def _build_prompt_context(connection: sqlite3.Connection, snapshot_month: str, settings: AppSettings) -> dict:
    feature_row = connection.execute(
        "SELECT * FROM derived_features_monthly WHERE snapshot_month = ?",
        (snapshot_month,),
    ).fetchone()
    tax_row = connection.execute(
        "SELECT * FROM tax_tracker_ytd WHERE tax_year = ?",
        (int(snapshot_month.split("-")[0]),),
    ).fetchone()
    personal_row = connection.execute(
        "SELECT * FROM personal_finance_snapshots WHERE snapshot_month = ?",
        (snapshot_month,),
    ).fetchone()
    tax_context = {
        "disposal_proceeds_ytd_eur": tax_row["disposal_proceeds_ytd_eur"] if tax_row else 0,
        "threshold_eur": 1000,
        "remaining_headroom_eur": tax_row["remaining_headroom_eur"] if tax_row else 1000,
        "consider_in_scoring": settings.consider_tax_threshold_in_scoring,
        "note": (
            "Threshold already crossed; use for awareness only."
            if not settings.consider_tax_threshold_in_scoring
            else "Use as an active scoring input."
        ),
    }
    market_context = json.loads(feature_row["feature_json"]) if feature_row else {}
    return {
        "snapshot_month": snapshot_month,
        "budget_context": {
            "min_eur": settings.monthly_budget_min_eur,
            "max_eur": settings.monthly_budget_max_eur,
        },
        "tax_context_fi": tax_context,
        "investor_profile": {
            "employment_status": personal_row["employment_status"] if personal_row else "unknown",
            "net_income_eur": personal_row["net_income_eur"] if personal_row else 0,
            "fixed_expenses_eur": personal_row["fixed_expenses_eur"] if personal_row else 0,
            "emergency_fund_eur": personal_row["emergency_fund_eur"] if personal_row else 0,
        },
        "allocation_model_inputs": market_context.get("allocation_model_inputs", {}),
        "timing_signal_inputs": market_context.get("timing_signal_inputs", {}),
        "risk_monitor_flags": market_context.get("risk_monitor_flags", {}),
        "market_context": market_context,
    }


def _fallback_payload(snapshot_month: str, settings: AppSettings) -> RecommendationPayload:
    allocation_amount = settings.monthly_budget_max_eur
    return RecommendationPayload(
        default_decision="proceed_with_standing_dca",
        discretionary_trigger_reason=None,
        asset_scores=[
            {
                "asset_ticker": "VWCE",
                "score": 74,
                "rationale": "DCA baseline recommendation due to uncertainty and concentration preference.",
                "confidence": 0.63,
            }
        ],
        recommended_allocation=[{"asset_ticker": "VWCE", "amount_eur": float(allocation_amount)}],
        risk_flags=["Claude fallback used; verify external API settings."],
        assumptions=[f"Snapshot month: {snapshot_month}"],
        manual_review_checklist=["Review against your Nordnet/Nordea standing plan before acting."],
    )


def run_scoring(connection: sqlite3.Connection, settings: AppSettings, snapshot_month: str) -> RecommendationPayload:
    context = _build_prompt_context(connection, snapshot_month, settings)
    last_month_assets = [
        row["asset_ticker"]
        for row in connection.execute(
            """
            SELECT json_extract(allocation_json, '$[0].asset_ticker') AS asset_ticker
            FROM recommendations_monthly
            ORDER BY snapshot_month DESC
            LIMIT 1
            """
        ).fetchall()
        if row["asset_ticker"]
    ]

    if not settings.anthropic_api_key:
        payload = _fallback_payload(snapshot_month, settings)
        return apply_guardrails(payload, last_month_assets)

    client = Anthropic(api_key=settings.anthropic_api_key)
    system_prompt = (
        "You are an investment analysis assistant. Never execute trades. "
        "Always provide recommendation for manual review. "
        "Default to standing DCA and keep recommendations concentrated to 1-2 assets. "
        "Treat timing signals as low-frequency behavioral guidance for a monthly DCA investor."
    )
    user_prompt = (
        "Return JSON only. Schema keys: default_decision, discretionary_trigger_reason, "
        "asset_scores, recommended_allocation, risk_flags, assumptions, manual_review_checklist. "
        f"Context: {json.dumps(context)}"
    )
    message = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=1200,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text = message.content[0].text if message.content else "{}"
    clean = re.sub(r"```json\s*|\s*```", "", text).strip()
    payload = RecommendationPayload.model_validate_json(clean)
    return apply_guardrails(payload, last_month_assets)

