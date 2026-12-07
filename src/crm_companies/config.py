"""运行配置：数据库连接串、相似度阈值、分页上限只从环境变量读取。"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """所有配置项通过环境变量注入，不在代码或配置文件里写死连接串。"""

    model_config = SettingsConfigDict(env_prefix="CRM_", env_file=None, extra="ignore")

    database_url: str  # 必填：CRM_DATABASE_URL
    similarity_threshold: float = 0.3
    default_page_size: int = 20
    max_page_size: int = 100
    sql_echo: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
