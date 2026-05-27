"""共享 Pydantic 模型 — 跨 router 复用的通用类型"""
from __future__ import annotations

from datetime import datetime
from typing import Generic, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")


class BatchDeleteRequest(BaseModel):
    """批量删除请求 — 统一 products/tasks 等模块的批量删除"""
    ids: list[int] = Field(max_length=500)


class PaginationParams(BaseModel):
    """分页查询参数"""
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class BaseTaskOut(BaseModel):
    """通用后台任务输出 — batch_image / seedance / selection 共用"""
    id: int
    user_id: int
    status: str
    error_msg: str = ""
    progress_pct: int = 0
    config_json: str = "{}"
    result_json: str = "{}"
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class TaskListOut(BaseModel, Generic[T]):
    """通用分页列表响应"""
    total: int
    items: list[T]
