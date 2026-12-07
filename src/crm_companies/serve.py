"""容器入口：监听地址与端口从环境变量读取。

容器内需要监听全部网卡（默认值即容器惯例）；本地开发可直接用
`python -m uvicorn crm_companies.main:app`（uvicorn 自身默认只监听回环）。
"""
from __future__ import annotations

import os

import uvicorn

DEFAULT_HOST = "0.0.0.0"  # noqa: S104 - 容器内必须监听全部网卡


def main() -> None:
    host = os.environ.get("APP_HOST", DEFAULT_HOST)
    port = int(os.environ.get("APP_PORT", "8000"))
    uvicorn.run("crm_companies.main:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
