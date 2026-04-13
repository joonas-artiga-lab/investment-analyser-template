from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "investment-analyser"
    environment: str = "dev"

    data_dir: Path = Path("data")
    db_path: Path = Path("data/investment_analyser.db")
    raw_data_dir: Path = Path("data/raw")
    report_dir: Path = Path("data/reports")
    input_dir: Path = Path("data/inputs")

    fred_api_key: str = Field(default="")
    anthropic_api_key: str = Field(default="")
    anthropic_model: str = Field(default="claude-sonnet-4-6")

    monthly_budget_min_eur: int = 400
    monthly_budget_max_eur: int = 500
    consider_tax_threshold_in_scoring: bool = False

