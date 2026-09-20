"""本地应用配置。Local application settings."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """从环境变量或 .env 读取阶段1配置。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="MEMFLOW_",
        extra="ignore",
    )

    db_path: Path = Path("data/memflow_mail.sqlite3")

