"""SQLite 持久化层 (SQLModel)。"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Optional

from sqlmodel import Field, Session, SQLModel, create_engine, select

DB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "app.db")

_engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})


class Task(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    type: str  # hero | detail | replica
    title: str
    status: str = "collecting"  # collecting | planning | confirmed | generating | done | failed
    product_info: Optional[str] = None  # JSON str (Qwen-VL 反推结果)
    plan_selected: Optional[str] = None  # A | B | C
    plans_json: Optional[str] = None  # 3 方案 JSON
    upload_ids: Optional[str] = None  # JSON list of uploads paths
    settings: Optional[str] = None  # JSON: floors_count, aspect_ratio, resolution, language, platform, extra
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class Floor(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="task.id", index=True)
    order: int
    name: str = ""  # 如 "主图" "核心卖点" "面料细节"
    prompt: Optional[str] = None
    aspect_ratio: str = "1:1"
    resolution: str = "2K"
    preserve: str = "outfit"  # strict / outfit / loose - 保真强度
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Variant(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    floor_id: int = Field(foreign_key="floor.id", index=True)
    image_url: str
    is_current: bool = False
    quality_score: Optional[float] = None
    quality_json: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Message(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="task.id", index=True)
    role: str  # user | assistant | system | tool
    content: str
    meta: Optional[str] = None  # JSON (如引用的图片 ids)
    created_at: datetime = Field(default_factory=datetime.utcnow)


def init_db() -> None:
    SQLModel.metadata.create_all(_engine)


def get_session() -> Session:
    return Session(_engine)
