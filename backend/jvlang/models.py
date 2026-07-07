from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, Boolean, DateTime, Text, Float, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from jvlang.database import Base


class DevicePair(Base):
    """配对码 + 设备 token 记录。agent 注册后等待用户在前端 claim。"""
    __tablename__ = "device_pairs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(8), unique=True, index=True)
    agent_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    agent_token: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, unique=True)
    machine_name: Mapped[str] = mapped_column(String(200), default="")
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jvlang_users.id"), nullable=True, index=True)
    bound: Mapped[bool] = mapped_column(Boolean, default=False)
    bound_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # code 有效期；过期后 claim/pair-status 拒绝
    code_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # token 是否已被 agent 取过；取过一次后置 True，再查 pair-status 不再返回 token
    token_consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    # claim 失败次数，达到阈值后该 code 作废
    claim_attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jvlang_users.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(500), default="")
    price: Mapped[str] = mapped_column(String(50), default="")
    sale_price: Mapped[str] = mapped_column(String(50), default="")
    sale_title: Mapped[str] = mapped_column(String(500), default="")
    url: Mapped[str] = mapped_column(String(2000), default="")
    style: Mapped[str] = mapped_column(String(200), default="")
    color: Mapped[str] = mapped_column(String(500), default="")
    season: Mapped[str] = mapped_column(String(200), default="")
    material: Mapped[str] = mapped_column(String(500), default="")
    fabric: Mapped[str] = mapped_column(String(200), default="")
    safety_level: Mapped[str] = mapped_column(String(100), default="")
    height: Mapped[str] = mapped_column(String(200), default="")
    gender: Mapped[str] = mapped_column(String(100), default="")
    main_images: Mapped[str] = mapped_column(Text, default="")
    sku_images: Mapped[str] = mapped_column(Text, default="")
    oss_image_urls: Mapped[str] = mapped_column(Text, default="")
    bg_image_url: Mapped[str] = mapped_column(Text, default="")
    ai_images: Mapped[str] = mapped_column(Text, default="[]")
    ai_features_json: Mapped[str] = mapped_column(Text, default="{}")
    source: Mapped[str] = mapped_column(String(50), default="tmall")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    crawled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    task_items: Mapped[list["TaskItem"]] = relationship(back_populates="product")


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jvlang_users.id"), nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(20))  # crawl / upload
    status: Mapped[str] = mapped_column(String(20), default="pending")
    schedule_type: Mapped[str] = mapped_column(String(20), default="immediate")
    cron_expr: Mapped[str] = mapped_column(String(100), default="")
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    items: Mapped[list["TaskItem"]] = relationship(back_populates="task", cascade="all, delete-orphan")


class TaskItem(Base):
    __tablename__ = "task_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"))
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id"), nullable=True)
    platform: Mapped[str] = mapped_column(String(50), default="")
    url: Mapped[str] = mapped_column(String(2000), default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    error_msg: Mapped[str] = mapped_column(Text, default="")

    task: Mapped["Task"] = relationship(back_populates="items")
    product: Mapped[Optional["Product"]] = relationship(back_populates="task_items")


class TaskFailure(Base):
    """Operational failure ledger for launch trial runs and unattended jobs."""
    __tablename__ = "task_failures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jvlang_users.id"), nullable=True, index=True)
    task_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tasks.id"), nullable=True, index=True)
    task_item_id: Mapped[Optional[int]] = mapped_column(ForeignKey("task_items.id"), nullable=True, index=True)
    task_type: Mapped[str] = mapped_column(String(50), default="", index=True)
    platform: Mapped[str] = mapped_column(String(50), default="", index=True)
    shop_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("shop_accounts.id"), nullable=True, index=True)
    shop_account_name: Mapped[str] = mapped_column(String(100), default="")
    operator_name: Mapped[str] = mapped_column(String(100), default="")
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id"), nullable=True, index=True)
    product_title: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(30), default="failed", index=True)
    failure_category: Mapped[str] = mapped_column(String(50), default="unknown", index=True)
    failure_detail: Mapped[str] = mapped_column(Text, default="")
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    retry_result: Mapped[str] = mapped_column(String(30), default="not_retried")
    owner: Mapped[str] = mapped_column(String(100), default="")
    manual_minutes: Mapped[int] = mapped_column(Integer, default=0)
    screenshot_path: Mapped[str] = mapped_column(String(1000), default="")
    log_ref: Mapped[str] = mapped_column(String(1000), default="")
    next_action: Mapped[str] = mapped_column(String(50), default="retry")
    high_value: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    notified: Mapped[bool] = mapped_column(Boolean, default=False)
    context_json: Mapped[str] = mapped_column(Text, default="{}")
    fixed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)


class Platform(Base):
    __tablename__ = "platforms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100))
    code: Mapped[str] = mapped_column(String(50), unique=True)
    login_active: Mapped[bool] = mapped_column(Boolean, default=False)
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class ShopAccount(Base):
    __tablename__ = "shop_accounts"
    __table_args__ = (
        UniqueConstraint("user_id", "platform_code", "account_name", name="uq_shop_account_user_platform_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    platform_code: Mapped[str] = mapped_column(String(50), default="doudian")
    account_name: Mapped[str] = mapped_column(String(100))
    external_shop_id: Mapped[str] = mapped_column(String(200), default="")
    external_shop_name: Mapped[str] = mapped_column(String(200), default="")
    identity_fingerprint: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class LoginState(Base):
    """Agent-local browser state metadata. Secrets/cookies stay on the Agent machine."""
    __tablename__ = "login_states"
    __table_args__ = (
        UniqueConstraint("user_id", "platform_code", "capability", "state_key", name="uq_login_state_user_capability_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    shop_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("shop_accounts.id"), nullable=True, index=True)
    platform_code: Mapped[str] = mapped_column(String(50), default="")
    capability: Mapped[str] = mapped_column(String(30), default="listing")
    scope: Mapped[str] = mapped_column(String(20), default="shop")
    agent_id: Mapped[str] = mapped_column(String(100), default="")
    state_key: Mapped[str] = mapped_column(String(200), default="")
    state_path_hint: Mapped[str] = mapped_column(String(500), default="")
    profile_path_hint: Mapped[str] = mapped_column(String(500), default="")
    state_sha256: Mapped[str] = mapped_column(String(100), default="")
    cookie_domains: Mapped[str] = mapped_column(Text, default="[]")
    login_status: Mapped[str] = mapped_column(String(30), default="unknown")
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    identity_snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class LoginSession(Base):
    """Visible login workflow state for the frontend."""
    __tablename__ = "login_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    shop_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("shop_accounts.id"), nullable=True, index=True)
    platform_code: Mapped[str] = mapped_column(String(50), default="")
    capability: Mapped[str] = mapped_column(String(30), default="listing")
    scope: Mapped[str] = mapped_column(String(20), default="shop")
    agent_id: Mapped[str] = mapped_column(String(100), default="")
    status: Mapped[str] = mapped_column(String(30), default="starting")
    message: Mapped[str] = mapped_column(String(500), default="")
    error_msg: Mapped[str] = mapped_column(Text, default="")
    identity_snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class PricingRule(Base):
    __tablename__ = "pricing_rules"
    __table_args__ = (
        UniqueConstraint("user_id", "platform_code", name="uq_pricing_user_platform"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    platform_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, default=None)
    profit_rate: Mapped[float] = mapped_column(default=0.20)
    fee_rate: Mapped[float] = mapped_column(default=0.05)
    pre_return_rate: Mapped[float] = mapped_column(default=0.35)
    post_return_rate: Mapped[float] = mapped_column(default=0.15)
    shipping_cost: Mapped[float] = mapped_column(default=3.5)
    payment_fee: Mapped[float] = mapped_column(default=0.006)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class PendingRegistration(Base):
    """注册验证码确认前暂存；验证通过后才创建 User。"""
    __tablename__ = "pending_registrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    verification_code: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    verification_code_expires: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    verification_failed: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class User(Base):
    __tablename__ = "jvlang_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, unique=True, index=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_code: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    verification_code_expires: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_failed_attempt: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # 验证码（注册/找回密码）输错计数，达 5 次 code 作废
    verification_failed: Mapped[int] = mapped_column(Integer, default=0)
    role: Mapped[str] = mapped_column(String(20), default="user")  # admin / user
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


# ══════════════════════════════════════════════════════════
# Selection module — 童装 AI 选品 6 张新表
# ══════════════════════════════════════════════════════════

class Tenant(Base):
    """Customer project/workspace used as the customization boundary."""
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(30), default="active", index=True)
    plan: Mapped[str] = mapped_column(String(50), default="default")
    agent_channel: Mapped[str] = mapped_column(String(50), default="stable")
    brand_json: Mapped[str] = mapped_column(Text, default="{}")
    app_config_json: Mapped[str] = mapped_column(Text, default="{}")
    config_version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class TenantMember(Base):
    """User membership in a tenant. Existing user_id isolation remains intact."""
    __tablename__ = "tenant_members"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_tenant_member_tenant_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    role: Mapped[str] = mapped_column(String(30), default="owner")
    status: Mapped[str] = mapped_column(String(30), default="active", index=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class SelectionTask(Base):
    __tablename__ = "selection_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    error_msg: Mapped[str] = mapped_column(Text, default="")
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class BatchImageTask(Base):
    """批量 AI 模特生图任务"""
    __tablename__ = "batch_image_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    error_msg: Mapped[str] = mapped_column(Text, default="")
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class SeedanceTask(Base):
    """AI 商品视频生成任务 (Seedance 2.0)"""
    __tablename__ = "seedance_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    error_msg: Mapped[str] = mapped_column(Text, default="")
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class SalesSnapshot(Base):
    __tablename__ = "sales_snapshots"
    __table_args__ = (
        UniqueConstraint("product_listing_id", "platform", "snapshot_date", name="uq_sales_listing_platform_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    shop_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("shop_accounts.id"), nullable=True, index=True)
    product_listing_id: Mapped[Optional[int]] = mapped_column(ForeignKey("product_listings.id"), nullable=True, index=True)
    platform: Mapped[str] = mapped_column(String(50), default="")
    snapshot_date: Mapped[str] = mapped_column(String(10), default="")
    sales_7d: Mapped[int] = mapped_column(Integer, default=0)
    sales_30d: Mapped[int] = mapped_column(Integer, default=0)
    stock: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class ProductListing(Base):
    """商品上架记录 — 一个品可以上到多个店铺，监控按店铺+标题匹配"""
    __tablename__ = "product_listings"
    __table_args__ = (
        UniqueConstraint("product_id", "shop_account_id", name="uq_listing_product_shop"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    shop_account_id: Mapped[int] = mapped_column(ForeignKey("shop_accounts.id"), index=True)
    sale_title: Mapped[str] = mapped_column(String(500), default="")
    sale_price: Mapped[str] = mapped_column(String(50), default="")
    platform_product_id: Mapped[str] = mapped_column(String(200), default="")
    listed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class ProductListingMonitorIgnore(Base):
    """Per-platform monitor ignore for listings confirmed absent/downstream delisted."""
    __tablename__ = "product_listing_monitor_ignores"
    __table_args__ = (
        UniqueConstraint("product_listing_id", name="uq_monitor_ignore_listing"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    product_listing_id: Mapped[int] = mapped_column(ForeignKey("product_listings.id"), index=True)
    shop_account_id: Mapped[int] = mapped_column(ForeignKey("shop_accounts.id"), index=True)
    platform: Mapped[str] = mapped_column(String(50), default="", index=True)
    reason: Mapped[str] = mapped_column(String(100), default="confirmed_missing")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class ImageTextContent(Base):
    """AI 生成的图文内容 + 跨平台发布记录"""
    __tablename__ = "image_text_contents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    shop_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("shop_accounts.id"), nullable=True, index=True)
    product_listing_id: Mapped[Optional[int]] = mapped_column(ForeignKey("product_listings.id"), nullable=True, index=True)
    platform: Mapped[str] = mapped_column(String(20), index=True)
    title: Mapped[str] = mapped_column(String(500), default="")
    published_title: Mapped[str] = mapped_column(String(500), default="")
    title_match_key: Mapped[str] = mapped_column(String(500), default="", index=True)
    body: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(Text, default="[]")
    image_urls: Mapped[str] = mapped_column(Text, default="[]")
    platform_content_id: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    error_msg: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    product: Mapped["Product"] = relationship("Product")


class ContentSnapshot(Base):
    """图文热度每日快照"""
    __tablename__ = "content_snapshots"
    __table_args__ = (
        UniqueConstraint("content_id", "snapshot_date", name="uq_content_snapshot_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("image_text_contents.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    platform: Mapped[str] = mapped_column(String(20), index=True)
    snapshot_date: Mapped[str] = mapped_column(String(10))
    views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    collects: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    engagement_rate: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class XhsNoteMetric(Base):
    """小红书笔记监控统一表：合并千帆后台和创作者中心抓取结果。"""
    __tablename__ = "xhs_note_metrics"
    __table_args__ = (
        UniqueConstraint("note_key", name="uq_xhs_note_metric_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    note_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jvlang_users.id"), nullable=True, index=True)
    shop_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("shop_accounts.id"), nullable=True, index=True)
    account_name: Mapped[str] = mapped_column(String(100), default="")
    title: Mapped[str] = mapped_column(String(500), default="")
    title_match_key: Mapped[str] = mapped_column(String(500), default="", index=True)
    published_at: Mapped[str] = mapped_column(String(50), default="")
    ark_views: Mapped[int] = mapped_column(Integer, default=0)
    creator_views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    collects: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(50), default="")
    pay_gmv: Mapped[int] = mapped_column(Integer, default=0)
    pay_order_count: Mapped[int] = mapped_column(Integer, default=0)
    ark_raw_json: Mapped[str] = mapped_column(Text, default="{}")
    creator_raw_json: Mapped[str] = mapped_column(Text, default="{}")
    matched_content_id: Mapped[Optional[int]] = mapped_column(ForeignKey("image_text_contents.id"), nullable=True, index=True)
    matched_product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id"), nullable=True, index=True)
    match_status: Mapped[str] = mapped_column(String(30), default="unmatched", index=True)
    match_method: Mapped[str] = mapped_column(String(50), default="")
    match_reason: Mapped[str] = mapped_column(String(200), default="")
    matched_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class SchemaVersion(Base):
    """数据库迁移版本追踪"""
    __tablename__ = "schema_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, unique=True)
    description: Mapped[str] = mapped_column(String(200), default="")
    applied_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
