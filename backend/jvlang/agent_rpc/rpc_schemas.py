"""RPC 参数 Pydantic 验证模型 — 防止 Agent-Cloud 通信参数漂移"""
from __future__ import annotations

from typing import Any

try:
    from pydantic import BaseModel, Field
except ImportError:
    # EXE 未打包 pydantic → 所有 schema 退化为透传模式
    SCHEMA_MAP: dict = {}

    def validate_rpc(method: str, params: dict) -> dict:
        return params
else:
    # ── crawl_url ──

    class CrawlUrlParams(BaseModel):
        url: str
        source: str = ""
        account_name: str = ""
        browser_mode: str = "foreground"

    # ── upload_batch ──

    class UploadBatchParams(BaseModel):
        platform: str
        items: list[dict[str, Any]] = Field(..., min_length=1)
        account_name: str = ""
        browser_mode: str = "foreground"

    # ── 3e3e_selection ──

    class SelectionParams(BaseModel):
        max_items: int = Field(default=0, ge=0)
        user_id: int | None = None
        account_name: str = ""
        browser_mode: str = "foreground"

    # ── publish_content ──

    class PublishContentParams(BaseModel):
        platform: str
        content_type: str = "image_text"
        title: str
        content: str = ""
        body: str = ""
        tags: list[str] = Field(default_factory=list)
        images: list[str] = Field(default_factory=list)
        account_name: str = ""
        shop_account_id: int | None = None
        capability: str = ""
        product_id: str | int | None = ""
        platform_product_id: str = ""
        product_name: str = ""
        product_keyword: str = ""
        dry_run: bool = False
        browser_mode: str = "foreground"

    # ── content_monitor ──

    class ContentMonitorParams(BaseModel):
        platform: str
        source: str = "all"
        content_ids: list[str] = Field(default_factory=list)
        contents: list[dict[str, Any]] = Field(default_factory=list)
        account_name: str = ""
        shop_account_id: int | None = None
        capability: str = ""
        browser_mode: str = "foreground"
        limit: int = Field(default=50, ge=1, le=200)
        max_scrolls: int = Field(default=20, ge=0, le=80)
        timeout: int = Field(default=120, ge=10, le=300)
        scrolls: int = Field(default=3, ge=0, le=20)
        keep_open: bool = False

    # ── batch_generate ──

    class BatchGenerateParams(BaseModel):
        clothing_folder: str
        model_path: str
        ref_folder: str = ""
        prompt: str = ""
        all_refs: bool = False
        per_item: int = Field(default=1, ge=1, le=50)
        concurrency: int = Field(default=5, ge=1, le=20)
        retries: int = Field(default=2, ge=0, le=10)
        timeout: int = Field(default=180, ge=30, le=600)
        api_base: str = "https://api.apiyi.com/v1"
        api_key: str
        model: str = "gpt-image-2-all"

    # ── seedance_video ──

    class SeedanceVideoParams(BaseModel):
        model_image_path: str
        dance_video_path: str
        prompt: str = ""
        ratio: str = "9:16"
        resolution: str = "720p"
        duration: int = Field(default=5, ge=5, le=10)
        output_dir: str = ""
        api_key: str
        oss_bucket: str = ""
        oss_endpoint: str = "https://oss-cn-hangzhou.aliyuncs.com"
        oss_ak: str = ""
        oss_sk: str = ""

    # ── registry ──

    SCHEMA_MAP: dict[str, type[BaseModel]] = {
        "crawl_url": CrawlUrlParams,
        "upload_batch": UploadBatchParams,
        "3e3e_selection": SelectionParams,
        "publish_content": PublishContentParams,
        "content_monitor": ContentMonitorParams,
        "batch_generate": BatchGenerateParams,
        "seedance_video": SeedanceVideoParams,
    }

    def validate_rpc(method: str, params: dict) -> dict:
        """验证并规范化 RPC 参数。无 schema 的 method 直接放行。"""
        model = SCHEMA_MAP.get(method)
        if model is None:
            return params
        return model(**params).model_dump()
