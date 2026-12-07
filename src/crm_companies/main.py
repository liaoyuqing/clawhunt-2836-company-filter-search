"""FastAPI 应用入口。"""
from __future__ import annotations

from fastapi import FastAPI

from .api import router as companies_router

app = FastAPI(
    title="会员空间平台 · CRM 企业列表服务",
    version="1.0.0",
    description="S2-CRM-025：企业列表筛选与搜索（名称模糊、信用代码精确、在册会籍过滤）。",
)
app.include_router(companies_router)


@app.get("/healthz", tags=["ops"])
def healthz() -> dict[str, str]:
    return {"status": "ok"}
