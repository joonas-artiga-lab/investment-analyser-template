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

