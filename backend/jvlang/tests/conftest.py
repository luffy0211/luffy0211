import os
import sys
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

os.environ.setdefault("JVLANG_SECRET_KEY", "test-secret-key-ralph-test-suite")

BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKEND_MAIN = os.path.join(BACKEND_ROOT, "main.py")


def _ensure_backend_main_import_path():
    while BACKEND_ROOT in sys.path:
        sys.path.remove(BACKEND_ROOT)
    sys.path.insert(0, BACKEND_ROOT)
    loaded_main = sys.modules.get("main")
    loaded_path = os.path.abspath(getattr(loaded_main, "__file__", "")) if loaded_main else ""
    if loaded_path and loaded_path != os.path.abspath(BACKEND_MAIN):
        sys.modules.pop("main", None)


_ensure_backend_main_import_path()

from jvlang.database import Base, get_db
from jvlang.models import User
from jvlang.routers.auth import _hash_password, _make_tokens

TEST_DATABASE_URL = "sqlite+aiosqlite://"


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine):
    TestSession = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with TestSession() as session:
        yield session


@pytest_asyncio.fixture(scope="function")
async def async_client(db_session):
    _ensure_backend_main_import_path()
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


@pytest_asyncio.fixture(scope="function")
async def auth_headers(async_client, db_session):
    user = User(
        username="testuser",
        email="test@example.com",
        password_hash=_hash_password("testpass123"),
        email_verified=True,
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    access_token, _ = _make_tokens(user.id)
    return {"Authorization": f"Bearer {access_token}"}
