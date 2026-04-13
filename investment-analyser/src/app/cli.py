from __future__ import annotations

import argparse
import logging
from datetime import date

from src.app.logging_config import configure_logging
from src.app.settings import AppSettings
from src.pipelines.features import run_feature_pipeline
from src.pipelines.ingestion import run_monthly_ingestion
from src.pipelines.inputs import import_personal_snapshot, import_positions, import_transactions
from src.pipelines.scoring import run_scoring_pipeline
from src.reporting.monthly_report import generate_monthly_report
from src.storage.database import connect_db, initialize_schema

logger = logging.getLogger(__name__)


def _seed_assets_and_accounts(connection) -> None:
    connection.execute(
        """
        INSERT OR IGNORE INTO assets (
            asset_id, ticker, isin, name, asset_type, currency, ter, aum, distribution_type, active
        ) VALUES
            (1, 'PWR',  'US74762E1029', 'Quanta Services Inc',                                   'STOCK', 'USD', 0.50,  NULL, 'DIST', 1),
            (2, 'QDVE', 'IE00B3WJKG14', 'iShares S&P 500 IT Sector UCITS ETF USD Acc',           'ETF',   'USD', 0.25,  NULL, 'ACC',  1),
            (3, 'ASWC', 'IE000OJ5TQP4', 'HANetf Future of Defence UCITS ETF Acc',                'ETF',   'USD', 0.49,  NULL, 'ACC',  1),
            (4, 'EUNK', 'IE00B4K48X80', 'iShares Core MSCI Europe UCITS ETF EUR Acc',            'ETF',   'EUR', 0.12,  NULL, 'ACC',  1),
            (5, 'IQQH', 'IE00B1XNHC34', 'iShares Global Clean Energy Transition UCITS ETF Dist', 'ETF',   'USD', 0.65,  NULL, 'DIST', 1),
            (6, 'ICGA', 'IE00BJ5JPG56', 'iShares MSCI China UCITS ETF USD Acc',                  'ETF',   'USD', 0.28,  NULL, 'ACC',  1);
        """
    )
    connection.execute(
        """
        INSERT OR IGNORE INTO brokers_accounts (account_id, broker_name, account_type, currency) VALUES
            (1, 'Nordea',  'OST',     'EUR'),
            (2, 'Nordea',  'taxable', 'EUR'),
            (3, 'Nordnet', 'taxable', 'EUR');
        """
    )
    connection.commit()

def _seed_asset_universe(connection) -> None:
    """
    Curated universe of UCITS-compliant assets available to a Finnish retail investor.
    All ETFs verified as UCITS/EU-domiciled (Ireland or Luxembourg).
    TERs and ISINs verified as of 2026-04 — check justETF.com for updates.
    """
    assets = [
        # --- BROAD GLOBAL ---
        ("VWCE", "IE00BK5BQT80", "Vanguard FTSE All-World UCITS ETF Acc",
         "equity_etf", "global", "broad_market", 0.22, 18.0, "ACC", "IE", "USD", 1, 0,
         "Best single-fund global exposure. 3700+ stocks, 60% US, 40% rest. Gold standard for simplicity.", "2026-04"),

        ("EUNL", "IE00B4L5Y983", "iShares Core MSCI World UCITS ETF Acc",
         "equity_etf", "global_developed", "broad_market", 0.20, 80.0, "ACC", "IE", "USD", 1, 0,
         "Developed markets only, no EM. Very large AUM, extremely liquid. Excludes China/EM.", "2026-04"),

        ("IXUA", "IE000R4ZNTN3", "iShares MSCI World ex USA UCITS ETF Acc",
         "equity_etf", "global_ex_us", "broad_market", 0.15, 4.0, "ACC", "IE", "USD", 1, 0,
         "Lowest TER for ex-US developed exposure. Key diversifier against US concentration. Planned addition.", "2026-04"),

        # --- US ---
        ("CSPX", "IE00B5BMR087", "iShares Core S&P 500 UCITS ETF USD Acc",
         "equity_etf", "us", "broad_market", 0.07, 90.0, "ACC", "IE", "USD", 1, 0,
         "Lowest cost broad US exposure. Better than IUIT for pure market beta without sector tilt.", "2026-04"),

        # --- EUROPE ---
        ("EUNK", "IE00B4K48X80", "iShares Core MSCI Europe UCITS ETF EUR Acc",
         "equity_etf", "europe", "broad_market", 0.12, 8.0, "ACC", "IE", "EUR", 1, 0,
         "Currently held. Broad Europe, EUR-denominated, low TER. Core European holding.", "2026-04"),

        ("VEUR", "IE00B945VV12", "Vanguard FTSE Developed Europe UCITS ETF Acc",
         "equity_etf", "europe", "broad_market", 0.10, 3.0, "ACC", "IE", "EUR", 1, 0,
         "Slightly cheaper alternative to IMAE. Similar coverage. Check Nordnet availability.", "2026-04"),

        # --- EMERGING MARKETS ---
        ("IS3N", "IE00BKM4GZ66", "iShares Core MSCI EM IMI UCITS ETF Acc",
         "equity_etf", "emerging_markets", "broad_market", 0.18, 20.0, "ACC", "IE", "USD", 1, 0,
         "Broadest EM exposure including small cap. Includes China ~25%.", "2026-04"),

        ("EMXC", "IE00BMG6Z821", "iShares MSCI EM ex-China UCITS ETF Acc",
         "equity_etf", "emerging_markets_ex_china", "broad_market", 0.18, 1.5, "ACC", "IE", "USD", 1, 0,
         "EM without China. Useful if bearish China or already overweight via ICGA. Verify Nordnet availability.", "2026-04"),

        ("ICGA", "IE00BJ5JPG56", "iShares MSCI China UCITS ETF Acc",
         "equity_etf", "china", "single_country", 0.18, 1.5, "ACC", "IE", "USD", 1, 0,
         "Currently held. Standalone China exposure. Consider exit strategy — plan is sell 2027 under 1000 EUR proceeds.", "2026-04"),

        # --- FACTOR ETFs ---
        ("IWVL", "IE00BP3QZB59", "iShares Edge MSCI World Value Factor UCITS ETF Acc",
         "equity_etf", "global_developed", "value", 0.30, 2.0, "ACC", "IE", "USD", 1, 0,
         "Value tilt on global developed. Historically outperforms over long cycles. Higher TER is the tradeoff.", "2026-04"),

        ("IWQU", "IE00BP3QZ601", "iShares Edge MSCI World Quality Factor UCITS ETF Acc",
         "equity_etf", "global_developed", "quality", 0.30, 2.5, "ACC", "IE", "USD", 1, 0,
         "Quality factor: high ROE, stable earnings, low leverage. Defensive tilt with growth characteristics.", "2026-04"),

        ("WSML", "IE00BF4RFH31", "iShares MSCI World Small Cap UCITS ETF Acc",
         "equity_etf", "global_developed", "small_cap", 0.35, 3.0, "ACC", "IE", "USD", 1, 0,
         "Small cap premium historically real over 10+ year horizons. Higher volatility in short term.", "2026-04"),

        ("IWMO", "IE00BP3QZ719", "iShares Edge MSCI World Momentum Factor UCITS ETF Acc",
         "equity_etf", "global_developed", "momentum", 0.30, 1.5, "ACC", "IE", "USD", 1, 0,
         "Momentum factor. Works well in trending markets. Can underperform sharply at trend reversals.", "2026-04"),

        # --- THEMATIC (currently held) ---
        ("QDVE", "IE00B3WJKG14", "iShares S&P 500 IT Sector UCITS ETF Acc",
         "equity_etf", "us", "sector_technology", 0.25, 5.0, "ACC", "IE", "USD", 1, 0,
         "Currently held Nordea taxable. High concentration US tech. Overlaps heavily with CSPX/EUNL tech holdings.", "2026-04"),

        ("ASWC", "IE000OJ5TQP4", "HANetf Future of Defence UCITS ETF Acc",
         "equity_etf", "global", "sector_defence", 0.49, 0.8, "ACC", "IE", "USD", 1, 0,
         "Currently held. NATO/cyber thesis. Higher TER justified by thematic exposure unavailable in broad funds.", "2026-04"),

        ("IQQH", "IE00B1XNHC34", "iShares Global Clean Energy Transition UCITS ETF Dist",
         "equity_etf", "global", "sector_clean_energy", 0.65, 2.0, "DIST", "IE", "USD", 1, 0,
         "Currently held. DIST structure creates annual tax drag. Switch to ACC version planned 2028 (proceeds <1000 EUR).", "2026-04"),

        ("CLEA", "IE00BMW3QX54", "iShares Global Clean Energy UCITS ETF Acc",
         "equity_etf", "global", "sector_clean_energy", 0.65, 1.0, "ACC", "IE", "USD", 1, 0,
         "ACC version of clean energy. Target switch from IQQH. Verify ticker and Nordnet availability before acting.", "2026-04"),

        # --- FIXED INCOME ---
        ("AGGH", "IE00BDBRDM35", "iShares Core Global Aggregate Bond EUR Hedged UCITS ETF Acc",
         "bond_etf", "global", "broad_bonds", 0.10, 5.0, "ACC", "IE", "EUR", 1, 0,
         "Lowest cost global bond exposure. EUR hedged removes FX risk. Consider adding as portfolio approaches house purchase.", "2026-04"),

        ("IBTE", "IE00BGPP6933", "iShares € Govt Bond 0-1yr UCITS ETF EUR Acc",
         "bond_etf", "europe", "short_duration_govt", 0.07, 3.0, "ACC", "IE", "EUR", 1, 0,
         "Near-cash equivalent. Low duration = minimal interest rate risk. Useful as dry powder alternative.", "2026-04"),

        ("EUNA", "IE00B3F81409", "iShares Core € Govt Bond UCITS ETF EUR Acc",
         "bond_etf", "europe", "govt_bonds", 0.07, 8.0, "ACC", "IE", "EUR", 1, 0,
         "Eurozone government bonds. Relevant as house purchase approaches and equity allocation should reduce.", "2026-04"),

        # --- NASDAQ ---
        ("CSNDX", "IE00B53SZB19", "iShares Nasdaq-100 UCITS ETF Acc",
         "equity_etf", "us", "sector_technology", 0.33, 12.0, "ACC", "IE", "USD", 1, 0,
         "Top 100 Nasdaq. Heavy tech overlap with QDVE. Not recommended given existing US tech concentration.", "2026-04"),

        # --- STOCKS (OST eligible) ---
        ("PWR", "US74762E1029", "Quanta Services Inc",
         "stock", "us", "sector_utilities_infrastructure", None, None, "DIST", "US", "USD", 1, 1,
         "Currently held in OST. Infrastructure/utilities. OST defers all gains. Hold long term.", "2026-04"),

    ]

    connection.executemany(
        """
        INSERT OR IGNORE INTO asset_universe (
            ticker, isin, name, asset_class, region, factor, ter, aum_eur_bn,
            distribution_type, domicile, currency, nordnet_available, ost_eligible,
            notes, verified_date
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        assets,
    )
    connection.commit()
    logger.info("Asset universe seeded with %d assets.", len(assets))

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Investment analyser CLI")
    parser.add_argument("command", choices=["healthcheck", "run-monthly"])
    parser.add_argument("--month", default=date.today().strftime("%Y-%m"))
    parser.add_argument("--start-date", default=date.today().replace(day=1).isoformat())
    parser.add_argument("--end-date", default=date.today().isoformat())
    return parser.parse_args()


def main() -> None:
    configure_logging()
    args = _parse_args()
    settings = AppSettings()
    connection = connect_db(settings.db_path)
    initialize_schema(connection)
    _seed_assets_and_accounts(connection)
    _seed_asset_universe(connection)

    if args.command == "healthcheck":
        logger.info("Healthcheck OK. Database initialized at %s", settings.db_path)
        return

    snapshot_month = args.month
    run_monthly_ingestion(connection, settings, args.start_date, args.end_date)
    import_transactions(connection, settings.input_dir)
    import_positions(connection, settings.input_dir, snapshot_month)
    import_personal_snapshot(connection, settings.input_dir, snapshot_month)
    run_feature_pipeline(connection, snapshot_month)
    run_scoring_pipeline(connection, settings, snapshot_month)
    report_path = generate_monthly_report(connection, settings.report_dir, snapshot_month)
    logger.info("Monthly pipeline completed. Report: %s", report_path)


if __name__ == "__main__":
    main()

