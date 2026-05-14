from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录 .env 覆盖 shell 里已 export 的 OPENAI_*（避免与其它工具链的 MiniMax/OpenAI 全局变量冲突）
try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None  # type: ignore[misc, assignment]
else:
    _ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(_ENV_PATH, override=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = (
        "mysql+pymysql://root:CHANGE_ME@127.0.0.1:3306/xinjing?charset=utf8mb4"
    )
    # 勿在代码中写真实 Key，请使用环境变量或 .env（已在 .gitignore）
    openai_api_key: str = ""
    # 智谱 BigModel OpenAI 兼容网关；使用官方 OpenAI 时改为 https://api.openai.com/v1
    openai_base_url: str = "https://open.bigmodel.cn/api/paas/v4"
    # 智谱：免费/通用可用 glm-4.7-flash；名称须与控制台「模型编码」一致（旧名 glm-4-flash 已无效）
    openai_model: str = "glm-4.7-flash"
    # 智谱 chat/completions 的 max_tokens；留空且使用 glm-5.x / glm-4.7 时默认 65536
    openai_max_tokens: int | None = Field(default=None)
    # 仅对智谱 glm-5.x、glm-4.7 等请求附加 thinking；不需要时设为 false
    openai_thinking_enabled: bool = Field(default=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()

