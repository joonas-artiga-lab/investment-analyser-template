from __future__ import annotations

from src.models.contracts import RecommendationPayload


def apply_guardrails(payload: RecommendationPayload, last_month_assets: list[str]) -> RecommendationPayload:
    if len(payload.recommended_allocation) > 2:
        payload.recommended_allocation = payload.recommended_allocation[:2]
        payload.risk_flags.append(
            "Allocation trimmed to max 2 assets to keep DCA compounding concentrated."
        )

    if payload.default_decision == "consider_additional_discretionary_entry" and not payload.discretionary_trigger_reason:
        payload.default_decision = "proceed_with_standing_dca"
        payload.risk_flags.append("Discretionary recommendation lacked explicit trigger reason.")

    recommended_assets = [row.asset_ticker for row in payload.recommended_allocation]
    if last_month_assets and set(recommended_assets).isdisjoint(last_month_assets):
        payload.risk_flags.append(
            "All recommended assets differ from last month. Manual review needed to prevent fragmentation."
        )

    payload.manual_review_checklist.append(
        "Confirm recommendation remains manual review only. Do not auto-execute trades."
    )
    return payload

