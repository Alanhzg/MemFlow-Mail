"""本地应用配置。Local application settings."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.chinese_datetime import DEFAULT_TIMEZONE


DEFAULT_MEMORY_MIN_SCORE = 1.25


class Settings(BaseSettings):
    """从环境变量或 .env 读取本地应用配置。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="MEMFLOW_",
        extra="ignore",
    )

    db_path: Path = Path("data/memflow_mail.sqlite3")
    credential_key_path: Path = Path("data/credential.key")
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    model_provider: str = "mock"
    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    deepseek_timeout_seconds: float = 45
    memory_min_score: float = Field(default=DEFAULT_MEMORY_MIN_SCORE, ge=0, le=2)
    timezone: str = DEFAULT_TIMEZONE
    cors_methods: str = "GET,POST,PATCH,DELETE"

    def cors_origin_list(self) -> list[str]:
        """将逗号分隔的前端地址转换为 CORS 白名单。"""

        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def cors_method_list(self) -> list[str]:
        """将逗号分隔的 HTTP 方法转换为 CORS 允许方法。"""

        return [item.strip().upper() for item in self.cors_methods.split(",") if item.strip()]
