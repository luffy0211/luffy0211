from cachetools import TTLCache
from threading import Lock

_pricing_cache = TTLCache(maxsize=1000, ttl=300)
_pricing_lock = Lock()
_taxonomy_cache: list | None = None
_taxonomy_lock = Lock()


async def get_pricing_rule_cached(user_id: int, platform: str | None, session):
    from jvlang.models import PricingRule
    from sqlalchemy import select

    key = (user_id, platform or "_default")
    with _pricing_lock:
        if key in _pricing_cache:
            return _pricing_cache[key]

    stmt = select(PricingRule).where(PricingRule.user_id == user_id)
    if platform:
        stmt = stmt.where(PricingRule.platform_code == platform)
    else:
        stmt = stmt.where(PricingRule.platform_code == None)
    result = await session.execute(stmt)
    rule = result.scalars().first()

    if not rule and platform:
        result = await session.execute(
            select(PricingRule).where(PricingRule.user_id == user_id, PricingRule.platform_code == None)
        )
        rule = result.scalars().first()

    with _pricing_lock:
        _pricing_cache[key] = rule
    return rule


def invalidate_pricing_cache(user_id: int):
    with _pricing_lock:
        keys_to_drop = [k for k in _pricing_cache if k[0] == user_id]
        for k in keys_to_drop:
            del _pricing_cache[k]


async def get_taxonomy_cached(session):
    global _taxonomy_cache
    with _taxonomy_lock:
        if _taxonomy_cache is not None:
            return _taxonomy_cache
    from jvlang.models import ChildwearTaxonomy
    from sqlalchemy import select
    result = await session.execute(select(ChildwearTaxonomy))
    rows = result.scalars().all()
    with _taxonomy_lock:
        _taxonomy_cache = list(rows)
    return _taxonomy_cache


def invalidate_taxonomy_cache():
    global _taxonomy_cache
    with _taxonomy_lock:
        _taxonomy_cache = None
