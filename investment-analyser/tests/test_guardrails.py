from src.models.contracts import RecommendationPayload
from src.scoring.guardrails import apply_guardrails


def test_guardrails_trim_allocation() -> None:
    payload = RecommendationPayload(
        default_decision="proceed_with_standing_dca",
        discretionary_trigger_reason=None,
        asset_scores=[],
        recommended_allocation=[
            {"asset_ticker": "A", "amount_eur": 100},
            {"asset_ticker": "B", "amount_eur": 100},
            {"asset_ticker": "C", "amount_eur": 100},
        ],
        risk_flags=[],
        assumptions=[],
        manual_review_checklist=[],
    )
    output = apply_guardrails(payload, last_month_assets=["A"])
    assert len(output.recommended_allocation) == 2

