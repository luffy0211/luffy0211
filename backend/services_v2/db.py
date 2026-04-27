"""SQLite 持久化层 (SQLModel)。"""
from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import event, inspect, text
from sqlmodel import Field, Session, SQLModel, create_engine, select

DB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "app.db")

_engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
engine = _engine  # public alias for admin panel


@event.listens_for(_engine, "connect")
def _sqlite_pragmas(dbapi_conn, _):
    # WAL: 读写并发不互相阻塞;synchronous=NORMAL: 配合 WAL 足够安全且快
    # busy_timeout: 写锁冲突时等 5s 再报 SQLITE_BUSY,避免瞬时并发直接失败
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA busy_timeout=5000")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


class UserAccount(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str
    display_name: str = ""
    role: str = "user"
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class AuthSession(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="useraccount.id", index=True)
    token: str = Field(index=True, unique=True)
    expires_at: datetime
    created_at: datetime = Field(default_factory=datetime.utcnow)


class InviteCode(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(unique=True, index=True)
    created_by_id: int = Field(foreign_key="useraccount.id")
    used_by_id: Optional[int] = Field(default=None, foreign_key="useraccount.id")
    used_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ModelProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_user_id: int = Field(foreign_key="useraccount.id", index=True)
    name: str
    reference_image_ids: str = "[]"
    persona_prompt: Optional[str] = None
    gender: Optional[str] = None
    age_group: Optional[str] = None
    style_tags: Optional[str] = None
    is_default: bool = False
    status: str = "active"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class FlatlayTemplate(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_user_id: int = Field(foreign_key="useraccount.id", index=True)
    name: str
    reference_image_ids: str = "[]"
    description: Optional[str] = None
    shoot_type: str = "flatlay"   # "flatlay" | "hanger"
    sku_type: str = "single"      # "single" | "multi"
    is_default: bool = False
    status: str = "active"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class Task(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_user_id: Optional[int] = Field(default=None, foreign_key="useraccount.id", index=True)
    model_profile_id: Optional[int] = Field(default=None, foreign_key="modelprofile.id", index=True)
    model_profile_snapshot: Optional[str] = None
    flatlay_template_id: Optional[int] = Field(default=None, foreign_key="flatlaytemplate.id", index=True)
    flatlay_template_snapshot: Optional[str] = None
    type: str  # hero | detail | replica | video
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
    media_type: str = "image"  # image | video — Phase 2/3 视频分镜复用
    duration_sec: Optional[float] = None  # 计划时长(视频专用)
    scene_brief: Optional[str] = None  # 分镜描述(Phase 2 使用)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Variant(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    floor_id: int = Field(foreign_key="floor.id", index=True)
    image_url: str
    is_current: bool = False
    quality_score: Optional[float] = None
    quality_json: Optional[str] = None
    video_url: Optional[str] = None  # 视频片段 URL(media_type='video' 时使用)
    duration_sec: Optional[float] = None  # 实际时长,秒
    audio_url: Optional[str] = None  # 配音 URL(Phase 2 预留)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Message(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="task.id", index=True)
    role: str  # user | assistant | system | tool
    content: str
    meta: Optional[str] = None  # JSON (如引用的图片 ids)
    created_at: datetime = Field(default_factory=datetime.utcnow)


def _hash_default_password(password: str) -> str:
    import hashlib

    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256$120000${salt}${digest.hex()}"


def _add_column_if_missing(table: str, column: str, ddl: str) -> None:
    inspector = inspect(_engine)
    columns = {c["name"] for c in inspector.get_columns(table)}
    if column in columns:
        return
    with _engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))


def _migrate_task_columns() -> None:
    inspector = inspect(_engine)
    tables = set(inspector.get_table_names())
    if "task" in tables:
        _add_column_if_missing("task", "owner_user_id", "owner_user_id INTEGER")
        _add_column_if_missing("task", "model_profile_id", "model_profile_id INTEGER")
        _add_column_if_missing("task", "model_profile_snapshot", "model_profile_snapshot TEXT")
        _add_column_if_missing("task", "flatlay_template_id", "flatlay_template_id INTEGER")
        _add_column_if_missing("task", "flatlay_template_snapshot", "flatlay_template_snapshot TEXT")
    if "flatlaytemplate" in tables:
        _add_column_if_missing("flatlaytemplate", "shoot_type", "shoot_type TEXT DEFAULT 'flatlay'")
        _add_column_if_missing("flatlaytemplate", "sku_type", "sku_type TEXT DEFAULT 'single'")
    if "floor" in tables:
        _add_column_if_missing("floor", "media_type", "media_type TEXT DEFAULT 'image'")
        _add_column_if_missing("floor", "duration_sec", "duration_sec REAL")
        _add_column_if_missing("floor", "scene_brief", "scene_brief TEXT")
    if "variant" in tables:
        _add_column_if_missing("variant", "video_url", "video_url TEXT")
        _add_column_if_missing("variant", "duration_sec", "duration_sec REAL")
        _add_column_if_missing("variant", "audio_url", "audio_url TEXT")


def _ensure_default_admin() -> UserAccount:
    username = os.environ.get("ECOM_ADMIN_USERNAME", "admin")
    password = os.environ.get("ECOM_ADMIN_PASSWORD", "admin123")
    display_name = os.environ.get("ECOM_ADMIN_DISPLAY_NAME", "管理员")
    with get_session() as s:
        user = s.exec(select(UserAccount).where(UserAccount.username == username)).first()
        if user:
            return user
        user = UserAccount(
            username=username,
            password_hash=_hash_default_password(password),
            display_name=display_name,
            role="owner",
        )
        s.add(user)
        s.commit()
        s.refresh(user)
        print(f"[startup] 默认账号已创建: {username} / {password}")
        return user


def _backfill_legacy_tasks(owner_user_id: int) -> None:
    with get_session() as s:
        tasks = s.exec(select(Task).where(Task.owner_user_id == None)).all()
        for task in tasks:
            task.owner_user_id = owner_user_id
            s.add(task)
        if tasks:
            s.commit()
            print(f"[startup] 已回填 {len(tasks)} 个旧任务到默认账号")


def init_db() -> None:
    SQLModel.metadata.create_all(_engine)
    _migrate_task_columns()
    admin = _ensure_default_admin()
    if admin.id is not None:
        _backfill_legacy_tasks(admin.id)


def get_session() -> Session:
    return Session(_engine)
