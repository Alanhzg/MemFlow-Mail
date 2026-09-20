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
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    def cors_origin_list(self) -> list[str]:
        """将逗号分隔的前端地址转换为 CORS 白名单。"""

        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

