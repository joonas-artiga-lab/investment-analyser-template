import sqlite3
from pathlib import Path


def connect_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS assets (
    asset_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker TEXT NOT NULL,
    isin TEXT,
    name TEXT NOT NULL,
    asset_type TEXT NOT NULL,
    currency TEXT NOT NULL,
    ter REAL,
    aum REAL,
    distribution_type TEXT,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS brokers_accounts (
    account_id INTEGER PRIMARY KEY AUTOINCREMENT,
    broker_name TEXT NOT NULL,
    account_type TEXT NOT NULL,
    currency TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS positions_snapshots (
    snapshot_month TEXT NOT NULL,
    account_id INTEGER NOT NULL,
    asset_id INTEGER NOT NULL,
    units REAL NOT NULL,
    market_value_eur REAL NOT NULL,
    weight_pct REAL NOT NULL,
    PRIMARY KEY (snapshot_month, account_id, asset_id)
);

CREATE TABLE IF NOT EXISTS transactions (
    tx_id TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    account_id INTEGER NOT NULL,
    asset_id INTEGER NOT NULL,
    tx_type TEXT NOT NULL,
    units REAL NOT NULL,
    gross_amount_eur REAL NOT NULL,
    fees_eur REAL NOT NULL,
    proceeds_eur REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS macro_observations (
    date TEXT NOT NULL,
    series_key TEXT NOT NULL,
    value REAL NOT NULL,
    source TEXT NOT NULL,
    asof_timestamp TEXT NOT NULL,
    PRIMARY KEY (date, series_key, source)
);

CREATE TABLE IF NOT EXISTS valuation_observations (
    date TEXT NOT NULL,
    region TEXT NOT NULL,
    cape REAL,
    erp REAL,
    source TEXT NOT NULL,
    PRIMARY KEY (date, region, source)
);

CREATE TABLE IF NOT EXISTS personal_finance_snapshots (
    snapshot_month TEXT PRIMARY KEY,
    net_income_eur REAL NOT NULL,
    fixed_expenses_eur REAL NOT NULL,
    employment_status TEXT NOT NULL,
    emergency_fund_eur REAL NOT NULL,
    asp_balance_eur REAL NOT NULL,
    house_purchase_target_month TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS derived_features_monthly (
    snapshot_month TEXT PRIMARY KEY,
    risk_regime TEXT NOT NULL,
    curve_slope_bucket TEXT NOT NULL,
    tax_headroom_eur REAL NOT NULL,
    emergency_fund_gap_eur REAL NOT NULL,
    months_to_house_purchase INTEGER NOT NULL,
    feature_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS asset_scores_monthly (
    snapshot_month TEXT NOT NULL,
    asset_id INTEGER NOT NULL,
    score_0_100 REAL NOT NULL,
    rationale TEXT NOT NULL,
    confidence REAL NOT NULL,
    selected_for_dca INTEGER NOT NULL,
    PRIMARY KEY (snapshot_month, asset_id)
);

CREATE TABLE IF NOT EXISTS recommendations_monthly (
    snapshot_month TEXT PRIMARY KEY,
    default_action TEXT NOT NULL,
    budget_min_eur REAL NOT NULL,
    budget_max_eur REAL NOT NULL,
    allocation_json TEXT NOT NULL,
    risk_flags_json TEXT NOT NULL,
    review_required INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tax_tracker_ytd (
    tax_year INTEGER PRIMARY KEY,
    disposal_proceeds_ytd_eur REAL NOT NULL,
    threshold_eur REAL NOT NULL,
    remaining_headroom_eur REAL NOT NULL,
    last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id TEXT PRIMARY KEY,
    run_timestamp TEXT NOT NULL,
    source TEXT NOT NULL,
    status TEXT NOT NULL,
    records_ingested INTEGER NOT NULL,
    error_text TEXT
);

CREATE TABLE IF NOT EXISTS asset_universe (
    ticker TEXT PRIMARY KEY,
    isin TEXT,
    name TEXT NOT NULL,
    asset_class TEXT NOT NULL,
    region TEXT NOT NULL,
    factor TEXT NOT NULL,
    ter REAL,
    aum_eur_bn REAL,
    distribution_type TEXT NOT NULL,
    domicile TEXT,
    currency TEXT NOT NULL,
    nordnet_available INTEGER NOT NULL DEFAULT 1,
    ost_eligible INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    verified_date TEXT NOT NULL
);
"""


def initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA_SQL)
    connection.commit()

