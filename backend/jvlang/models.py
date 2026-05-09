from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, Boolean, DateTime, Text, Float, Date, ForeignKey, UniqueConstraint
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
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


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

class SelectionTask(Base):
    __tablename__ = "selection_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    platforms: Mapped[str] = mapped_column(Text, default="[]")
    gender: Mapped[str] = mapped_column(String(20), default="unisex")
    age_segment: Mapped[str] = mapped_column(String(20), default="xiao")
    strategy: Mapped[str] = mapped_column(String(20), default="blue_ocean")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    error_msg: Mapped[str] = mapped_column(Text, default="")
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    sources_attempted: Mapped[str] = mapped_column(Text, default="[]")
    sources_succeeded: Mapped[str] = mapped_column(Text, default="[]")
    sources_failed: Mapped[str] = mapped_column(Text, default="[]")
    candidates_raw_count: Mapped[int] = mapped_column(Integer, default=0)
    candidates_after_dedup: Mapped[int] = mapped_column(Integer, default=0)
    candidates_after_filter: Mapped[int] = mapped_column(Integer, default=0)
    candidates_top_n: Mapped[int] = mapped_column(Integer, default=0)
    llm_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    llm_total_cost_rmb: Mapped[float] = mapped_column(Float, default=0.0)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class SelectionCandidate(Base):
    __tablename__ = "selection_candidates"
    __table_args__ = (
        UniqueConstraint("task_id", "source", "source_item_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("selection_tasks.id"), index=True)
    source: Mapped[str] = mapped_column(String(20), default="")
    source_item_id: Mapped[str] = mapped_column(String(100), default="")
    source_url: Mapped[str] = mapped_column(String(2000), default="")
    source_shop_id: Mapped[str] = mapped_column(String(100), default="")
    title: Mapped[str] = mapped_column(String(500), default="")
    main_image_url: Mapped[str] = mapped_column(String(2000), default="")
    main_image_oss: Mapped[str] = mapped_column(String(2000), default="")
    sku_image_urls: Mapped[str] = mapped_column(Text, default="[]")
    detail_image_urls: Mapped[str] = mapped_column(Text, default="[]")
    cost_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sale_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    price_currency: Mapped[str] = mapped_column(String(10), default="CNY")
    season: Mapped[str] = mapped_column(String(20), default="")
    age_range: Mapped[str] = mapped_column(String(20), default="")
    gender: Mapped[str] = mapped_column(String(20), default="")
    style: Mapped[str] = mapped_column(String(100), default="")
    material: Mapped[str] = mapped_column(String(200), default="")
    safety_class: Mapped[str] = mapped_column(String(10), default="")
    safety_label: Mapped[bool] = mapped_column(Boolean, default=False)
    shop_name: Mapped[str] = mapped_column(String(200), default="")
    shop_age_years: Mapped[int] = mapped_column(Integer, default=0)
    shop_fans: Mapped[int] = mapped_column(Integer, default=0)
    is_factory: Mapped[bool] = mapped_column(Boolean, default=False)
    industry_belt: Mapped[str] = mapped_column(String(100), default="")
    region: Mapped[str] = mapped_column(String(100), default="")
    sales_30d: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sales_7d: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    review_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rating_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    associated_creators: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    associated_videos: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    keyword_search_index: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    online_products: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    listing_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    raw_payload: Mapped[str] = mapped_column(Text, default="{}")
    image_phash: Mapped[str] = mapped_column(String(32), default="")
    title_normalized: Mapped[str] = mapped_column(String(500), default="")
    crawled_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class SelectionScore(Base):
    __tablename__ = "selection_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("selection_tasks.id"), index=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("selection_candidates.id"), index=True)
    strategy: Mapped[str] = mapped_column(String(20), default="")
    total_score: Mapped[float] = mapped_column(Float, default=0.0)
    rule_score: Mapped[float] = mapped_column(Float, default=0.0)
    ai_adjustment: Mapped[int] = mapped_column(Integer, default=0)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    verdict: Mapped[str] = mapped_column(String(20), default="")
    trend_momentum: Mapped[float] = mapped_column(Float, default=0.0)
    blue_ocean: Mapped[float] = mapped_column(Float, default=0.0)
    season_fit: Mapped[float] = mapped_column(Float, default=0.0)
    profit_potential: Mapped[float] = mapped_column(Float, default=0.0)
    compliance_safety: Mapped[float] = mapped_column(Float, default=0.0)
    audience_match: Mapped[float] = mapped_column(Float, default=0.0)
    return_risk: Mapped[float] = mapped_column(Float, default=0.0)
    supply_stability: Mapped[float] = mapped_column(Float, default=0.0)
    rejection_flags: Mapped[str] = mapped_column(Text, default="[]")
    dimension_details: Mapped[str] = mapped_column(Text, default="{}")
    profit_breakdown: Mapped[str] = mapped_column(Text, default="{}")
    trend_chart_data: Mapped[str] = mapped_column(Text, default="[]")
    ai_reasoning: Mapped[str] = mapped_column(Text, default="")
    ai_key_strengths: Mapped[str] = mapped_column(Text, default="[]")
    ai_key_warnings: Mapped[str] = mapped_column(Text, default="[]")
    scorer_model: Mapped[str] = mapped_column(String(50), default="")
    verifier_model: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    scorer_version: Mapped[str] = mapped_column(String(20), default="v1.0")
    scored_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class SelectionTrend(Base):
    __tablename__ = "selection_trends"
    __table_args__ = (
        UniqueConstraint("source", "source_item_id", "snapshot_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(20), default="")
    source_item_id: Mapped[str] = mapped_column(String(100), default="")
    snapshot_date: Mapped[datetime] = mapped_column(Date)
    sales_30d: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sales_7d: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sales_1d: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    creators_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    videos_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    keyword_index: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    online_products: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    review_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rating_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    raw_payload: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class SelectionPick(Base):
    __tablename__ = "selection_picks"
    __table_args__ = (
        UniqueConstraint("user_id", "candidate_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("jvlang_users.id"), index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("selection_tasks.id"))
    candidate_id: Mapped[int] = mapped_column(ForeignKey("selection_candidates.id"))
    score_id: Mapped[Optional[int]] = mapped_column(ForeignKey("selection_scores.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="picked")
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id"), nullable=True)
    pick_note: Mapped[str] = mapped_column(String(500), default="")
    needs_detail_fetch: Mapped[bool] = mapped_column(Boolean, default=False)
    detail_fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    picked_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    listing_triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class ChildwearTaxonomy(Base):
    __tablename__ = "childwear_taxonomy"
    __table_args__ = (
        UniqueConstraint("category", "season", "age_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(100), default="")
    season: Mapped[str] = mapped_column(String(20), default="")
    age_range: Mapped[str] = mapped_column(String(20), default="")
    peak_start_week: Mapped[int] = mapped_column(Integer)
    peak_end_week: Mapped[int] = mapped_column(Integer)
    end_window_weeks: Mapped[int] = mapped_column(Integer, default=4)
    base_return_rate: Mapped[float] = mapped_column(Float, default=0.15)
    required_safety_class: Mapped[str] = mapped_column(String(10), default="B")
    typical_cost_low: Mapped[float] = mapped_column(Float, default=0.0)
    typical_cost_high: Mapped[float] = mapped_column(Float, default=0.0)
    typical_sale_low: Mapped[float] = mapped_column(Float, default=0.0)
    typical_sale_high: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[str] = mapped_column(Text, default="")
