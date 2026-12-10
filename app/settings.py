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
    # 链路追踪。默认关闭：未启用时不初始化 exporter、不开网络连接，
    # 测试与普通运行没有额外开销。
    otel_enabled: bool = False
    otel_endpoint: str = "http://127.0.0.1:4317"
    otel_service_name: str = "memflow-mail"
    otel_sample_ratio: float = 1.0

    # 本地文档白名单（逗号分隔的绝对或相对目录）。
    # 为空表示关闭文档检索：模型不会拿到任何外部资料，主链路行为不变。
    doc_roots: str = ""
    doc_max_results: int = 3

    # 计价按每百万 Token 配置；默认 0 表示"未配置"，不臆造价格。
    deepseek_price_input_per_1m: float = 0
    deepseek_price_output_per_1m: float = 0

    def estimate_cost(self, prompt_tokens: int | None, completion_tokens: int | None) -> float | None:
        """按配置单价折算一次调用的成本；任一单价未配置时返回 None。"""

        if prompt_tokens is None or completion_tokens is None:
            return None
        if self.deepseek_price_input_per_1m <= 0 and self.deepseek_price_output_per_1m <= 0:
            return None
        return (
            prompt_tokens / 1_000_000 * self.deepseek_price_input_per_1m
            + completion_tokens / 1_000_000 * self.deepseek_price_output_per_1m
        )

    def cors_origin_list(self) -> list[str]:
        """将逗号分隔的前端地址转换为 CORS 白名单。"""

        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def cors_method_list(self) -> list[str]:
        """将逗号分隔的 HTTP 方法转换为 CORS 允许方法。"""

        return [item.strip().upper() for item in self.cors_methods.split(",") if item.strip()]
