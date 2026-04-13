from typing import Literal, Optional

from pydantic import BaseModel, Field


class AssetScore(BaseModel):
    asset_ticker: str
    score: float = Field(ge=0, le=100)
    rationale: str
    confidence: float = Field(ge=0, le=1)


class AllocationRow(BaseModel):
    asset_ticker: str
    amount_eur: float = Field(gt=0)
    rationale: str = ""


class RecommendationPayload(BaseModel):
    portfolio_assessment: str = ""
    strategic_observations: list[str] = []
    default_decision: Literal[
        "proceed_with_standing_dca",
        "consider_additional_discretionary_entry",
    ]
    discretionary_trigger_reason: Optional[str] = None
    asset_scores: list[AssetScore]
    recommended_allocation: list[AllocationRow]
    risk_flags: list[str]
    assumptions: list[str]
    manual_review_checklist: list[str]

