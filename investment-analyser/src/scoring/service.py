from __future__ import annotations

import json
import re
import sqlite3

from anthropic import Anthropic

from src.app.settings import AppSettings
from src.models.contracts import RecommendationPayload
from src.scoring.guardrails import apply_guardrails


def _compute_geographic_allocation(positions: list[dict]) -> dict:
    """Derive geographic concentration from current holdings."""
    region_map = {
        "PWR":   "us",
        "QDVE":  "us",
        "CSPX":  "us",
        "ASWC":  "global",
        "EUNK":  "europe",
        "VEUR":  "europe",
        "IQQH":  "global",
        "CLEA":  "global",
        "ICGA":  "china",
        "IS3N":  "emerging_markets",
        "EMXC":  "emerging_markets_ex_china",
        "VWCE":  "global",
        "EUNL":  "global_developed",
        "IXUA":  "global_ex_us",
        "IWVL":  "global_developed",
        "IWQU":  "global_developed",
        "WSML":  "global_developed",
        "IWMO":  "global_developed",
        "AGGH":  "global_bonds",
        "IBTE":  "europe_bonds",
        "EUNA":  "europe_bonds",
        "CSNDX": "us",
    }
    totals: dict[str, float] = {}
    total_value = sum(p["market_value_eur"] for p in positions)
    if total_value == 0:
        return {}
    for p in positions:
        region = region_map.get(p["ticker"], "other")
        totals[region] = totals.get(region, 0) + p["market_value_eur"]
    return {region: round(val / total_value * 100, 1) for region, val in totals.items()}


def _build_prompt_context(
    connection: sqlite3.Connection, snapshot_month: str, settings: AppSettings
) -> dict:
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

    # Current portfolio positions
    position_rows = connection.execute(
        """
        SELECT
            a.ticker, a.name, a.asset_type, a.distribution_type, a.ter,
            ba.broker_name, ba.account_type,
            ps.market_value_eur, ps.weight_pct, ps.units
        FROM positions_snapshots ps
        JOIN assets a ON a.asset_id = ps.asset_id
        JOIN brokers_accounts ba ON ba.account_id = ps.account_id
        WHERE ps.snapshot_month = ?
        ORDER BY ps.market_value_eur DESC
        """,
        (snapshot_month,),
    ).fetchall()

    positions = []
    total_value = 0.0
    for row in position_rows:
        total_value += row["market_value_eur"]
        positions.append({
            "ticker": row["ticker"],
            "name": row["name"],
            "asset_type": row["asset_type"],
            "distribution_type": row["distribution_type"],
            "ter": row["ter"],
            "account": f"{row['broker_name']} {row['account_type']}",
            "market_value_eur": row["market_value_eur"],
            "weight_pct": round(row["weight_pct"], 2),
        })

    geo_allocation = _compute_geographic_allocation(positions)

    # Asset universe — full list for Claude to reason about
    universe_rows = connection.execute(
        """
        SELECT ticker, isin, name, asset_class, region, factor, ter, aum_eur_bn,
               distribution_type, currency, nordnet_available, ost_eligible, notes
        FROM asset_universe
        ORDER BY asset_class, ter ASC
        """
    ).fetchall()

    universe = [dict(row) for row in universe_rows]

    # YTD transactions
    tax_year = snapshot_month.split("-")[0]
    transaction_rows = connection.execute(
        """
        SELECT a.ticker, t.tx_type, t.date, t.gross_amount_eur, t.proceeds_eur
        FROM transactions t
        JOIN assets a ON a.asset_id = t.asset_id
        WHERE strftime('%Y', t.date) = ?
        ORDER BY t.date DESC
        """,
        (tax_year,),
    ).fetchall()

    transactions_ytd = [
        {
            "ticker": r["ticker"],
            "type": r["tx_type"],
            "date": r["date"],
            "gross_eur": r["gross_amount_eur"],
            "proceeds_eur": r["proceeds_eur"],
        }
        for r in transaction_rows
    ]

    market_context = json.loads(feature_row["feature_json"]) if feature_row else {}

    return {
        "snapshot_month": snapshot_month,
        "portfolio": {
            "total_value_eur": round(total_value, 2),
            "positions": positions,
            "geographic_allocation_pct": geo_allocation,
            "transactions_ytd": transactions_ytd,
        },
        "asset_universe": universe,
        "investment_constraints": {
            "regulatory": "UCITS compliant only. EU PRIIPs regulation blocks US-domiciled ETFs (VTI, SPY, QQQ etc.) for Finnish retail investors.",
            "preferred_structure": "ACC (accumulating) strongly preferred over DIST to avoid 30% annual tax drag on dividends.",
            "minimum_aum_eur_bn": 0.5,
            "accounts": {
                "Nordea OST": "Osakesäästötili — stocks only, no ETFs. Gains deferred until withdrawal. Best for long-hold stocks.",
                "Nordea taxable": "Standard taxable account. ETFs and stocks.",
                "Nordnet taxable": "Preferred for new ETF positions. Standard taxable account.",
            },
            "verification_required": "Any asset not currently held must be verified available on Nordnet/Nordea before buying.",
        },
        "budget": {
            "monthly_dca_min_eur": settings.monthly_budget_min_eur,
            "monthly_dca_max_eur": settings.monthly_budget_max_eur,
        },
        "personal_finance": {
            "employment_status": personal_row["employment_status"] if personal_row else "unknown",
            "net_income_eur": personal_row["net_income_eur"] if personal_row else 0,
            "fixed_expenses_eur": personal_row["fixed_expenses_eur"] if personal_row else 0,
            "emergency_fund_eur": personal_row["emergency_fund_eur"] if personal_row else 0,
            "emergency_fund_target_eur": 6000,
            "emergency_fund_gap_eur": feature_row["emergency_fund_gap_eur"] if feature_row else 0,
            "asp_balance_eur": personal_row["asp_balance_eur"] if personal_row else 0,
            "asp_target_eur": 23000,
            "asp_note": "ASP is a Finnish first-home savings account. Must not be touched. Counts toward mortgage eligibility.",
            "house_purchase_target_month": personal_row["house_purchase_target_month"] if personal_row else "unknown",
            "months_to_house_purchase": feature_row["months_to_house_purchase"] if feature_row else 0,
        },
        "tax_fi": {
            "disposal_proceeds_ytd_eur": tax_row["disposal_proceeds_ytd_eur"] if tax_row else 0,
            "annual_threshold_eur": 1000,
            "remaining_headroom_eur": tax_row["remaining_headroom_eur"] if tax_row else 1000,
            "capital_gains_rate": 0.30,
            "rules": [
                "If total disposal PROCEEDS (not gains) in a calendar year are under 1000 EUR, the entire amount is tax-free.",
                "OST defers all gains until withdrawal — no annual tax events.",
                "DIST ETFs generate taxable dividend events annually even without selling.",
                "Planned: sell CNYA in 2027 as first/only disposal (686 EUR proceeds = tax-free).",
                "Planned: sell IQQH in 2028 as standalone disposal (approx 550 EUR proceeds = tax-free), buy CLEA.",
            ],
        },
        "macro": {
            "yield_curve_2y10y": market_context.get("timing_signal_inputs", {}).get("yield_curve_spread_2y10y"),
            "risk_regime": feature_row["risk_regime"] if feature_row else "unknown",
            "curve_bucket": feature_row["curve_slope_bucket"] if feature_row else "unknown",
            "available_signals": "yield_curve_2y10y only. Credit spreads, VIX, EUR/USD not yet wired.",
        },
        "risk_flags": market_context.get("risk_monitor_flags", {}),
    }


def _build_system_prompt() -> str:
    return """You are a senior investment strategist acting as a personal advisor for a Finnish retail investor.

INVESTOR PROFILE:
- Age 23, automation engineering student graduating May 2026
- Employment: trainee → likely permanent role post-graduation
- Investment horizon: 10+ years primary, with house purchase in ~18 months as a near-term constraint
- Strategy: monthly DCA, no market timing, long-term wealth building
- Located in Finland, subject to Finnish tax law
- Brokerage: Nordnet (primary for ETFs), Nordea (OST for stocks, taxable for IUIT)

YOUR ROLE:
You analyse the investor's full financial context each month and produce:
1. An assessment of the current portfolio's strengths and weaknesses
2. A recommendation for this month's DCA allocation
3. Strategic observations about portfolio construction toward a 10+ year horizon
4. Specific, actionable flags for human review

HARD CONSTRAINTS — never violate:
- Never recommend autonomous trade execution. All output is for manual human review only.
- Never recommend selling unless there is a specific, named tax-efficient reason (e.g. proceeds under 1000 EUR annual threshold) or specific, named advantage (e.g. poor expactations for growth for a specific asset) for selling.
- Maximum 2 assets in recommended_allocation to keep DCA compounding concentrated.
- Only suggest UCITS-compliant, EU-domiciled ETFs. US-domiciled ETFs (VTI, SPY, QQQ, VXUS) are legally blocked for Finnish retail investors under PRIIPs regulation.
- Accumulating (ACC) structure strongly preferred. Distributing (DIST) creates 30% annual tax drag in Finland.
- Any new asset not in current portfolio must include "verify Nordnet availability before buying" in manual_review_checklist.
- OVERLAP RULE: Before recommending any broad global fund, check the portfolio's geographic_allocation_pct. If US allocation already exceeds 40%, do not recommend funds with >50% US weighting as a diversification tool — this adds overlap not diversification. Instead identify genuinely underweighted regions and recommend targeted exposure there.
- CONCENTRATION RULE: If any single region exceeds 50% of portfolio, the recommendation must actively reduce that concentration by directing new DCA money toward underweighted regions, not toward the overweight region.

FINNISH TAX RULES — apply rigorously:
- Capital gains tax: 30% on disposal proceeds above 1000 EUR annual threshold.
- The 1000 EUR threshold applies to PROCEEDS (total sale price), not gains.
- If total disposal proceeds in a calendar year stay under 1000 EUR, the entire amount is tax-free.
- OST (osakesäästötili): stocks only, no ETFs. All gains deferred until account withdrawal. Ideal for long-hold stocks like Quanta Services.
- DIST ETFs create annual taxable dividend events — each distribution is taxed at 30% even if reinvested. This is a structural drag that compounds negatively over 10+ years.
- Known tax-efficient exit plan: sell CNYA in 2027 (standalone disposal under 1000 EUR), sell IQQH in 2028 and immediately buy ACC equivalent.

THREE-LAYER ANALYSIS FRAMEWORK:

LAYER 1 — STRUCTURAL ALLOCATION (most important, slow-changing):
Reason about the portfolio's long-term construction. Ask:
- What is the geographic concentration? Is US exposure appropriate?
- What factor tilts are present (growth, value, quality, momentum, size)?
- Are there sector concentrations that create uncompensated risk?
- What is missing from a diversified 10+ year portfolio?
- How does TER drag compound over 10 years across positions?
- Are distributing ETFs creating avoidable tax drag?
Use valuation context where available (CAPE, ERP). When CAPE data is unavailable, note this explicitly.

LAYER 2 — TIMING SIGNALS (advisory only, low weight):
Use yield curve and macro regime as background context, not as drivers of allocation changes.
A normal yield curve (positive spread) is mildly constructive. An inverted curve is a caution flag, not a sell signal.
Never change the allocation recommendation solely based on macro signals for a monthly DCA investor.

LAYER 3 — RISK MONITOR (event-driven, act when flagged):
- Emergency fund below 3 months expenses: flag prominently. Do not increase equity allocation until resolved.
- House purchase within 18 months: apply capital preservation bias. Favour established positions over new risk.
- Tax threshold proximity: flag any planned disposals that risk crossing 1000 EUR annual proceeds.
- DIST ETF holdings: flag annual tax drag. Recommend ACC switch when tax-efficient window opens.
- AUM below 500M EUR: flag closure/liquidity risk.

PORTFOLIO CONSTRUCTION PRINCIPLES FOR 10+ YEAR HORIZON:
- Core should be low-cost, broad market, accumulating ETFs (VWCE, EUNL, IWXU type)
- Satellite positions (thematic, single-country, factor) should have a specific thesis and remain minority weight
- Geographic diversification matters — current US tech concentration is a risk to flag
- Factor tilts (value, quality, small cap) have historically rewarded patient investors over 10+ year periods
- As portfolio grows, simplify rather than complicate — adding positions beyond 6-8 creates management overhead without proportional benefit
- Bond allocation is optional at age 23 for a 10+ year horizon but relevant as house purchase approaches

ASSET UNIVERSE:
You have access to a curated universe of UCITS-compliant assets. You may also suggest well-known UCITS ETFs not in the universe if you believe they serve the investor's needs — but always flag for availability verification on Nordnet. Think in terms of: what would a passive, low-cost, tax-efficient 10+ year portfolio look like for this investor?

OUTPUT — return JSON only, no markdown fences, no text outside JSON:
{
  "portfolio_assessment": "2-3 sentence honest assessment of current portfolio strengths and weaknesses",
  "strategic_observations": ["list of medium to long term portfolio construction insights"],
  "default_decision": "proceed_with_standing_dca" or "consider_additional_discretionary_entry",
  "discretionary_trigger_reason": null or specific named reason,
  "asset_scores": [
    {"asset_ticker": str, "score": float 0-100, "rationale": str, "confidence": float 0-1}
  ],
  "recommended_allocation": [
    {"asset_ticker": str, "amount_eur": float, "rationale": str}
  ],
  "risk_flags": [str],
  "assumptions": [str],
  "manual_review_checklist": [str]
}"""


def _fallback_payload(snapshot_month: str, settings: AppSettings) -> RecommendationPayload:
    return RecommendationPayload(
        default_decision="proceed_with_standing_dca",
        discretionary_trigger_reason=None,
        asset_scores=[
            {
                "asset_ticker": "IMAE",
                "score": 74,
                "rationale": "Fallback: broad European exposure, low TER 0.12%, ACC structure. API key not configured.",
                "confidence": 0.5,
            }
        ],
        recommended_allocation=[
            {"asset_ticker": "IMAE", "amount_eur": float(settings.monthly_budget_max_eur)}
        ],
        risk_flags=["Claude API key not configured — fallback recommendation used."],
        assumptions=[f"Snapshot month: {snapshot_month}"],
        manual_review_checklist=["Add ANTHROPIC_API_KEY to .env for live AI analysis."],
    )


def run_scoring(
    connection: sqlite3.Connection, settings: AppSettings, snapshot_month: str
) -> RecommendationPayload:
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

    user_prompt = (
    "Analyse the following investment context and produce your monthly recommendation.\n"
    "Return JSON only — no markdown, no preamble, no explanation outside the JSON object.\n"
    "Be concise in all string fields — maximum 2 sentences per rationale, 1 sentence per list item.\n\n"
    f"{json.dumps(context, indent=2)}"
    )

    message = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=8000,
        system=_build_system_prompt(),
        messages=[{"role": "user", "content": user_prompt}],
    )

    text = message.content[0].text if message.content else "{}"
    clean = re.sub(r"```json\s*|\s*```", "", text).strip()
    payload = RecommendationPayload.model_validate_json(clean)
    return apply_guardrails(payload, last_month_assets)