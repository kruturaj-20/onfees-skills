# Template Pack A — Backend Core, Security, `FORCE RLS`, Settings Cascade, Email & Test Harness

Drop these production-hardened files directly into `backend/` when scaffolding any new multi-tenant FastAPI + PostgreSQL 17 application.

---

## 1. `backend/app/core/config.py` (Environment-Aware Settings)

```python
import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    PROJECT_NAME: str = os.getenv("PROJECT_NAME", "Enterprise Multi-Tenant ERP")
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://erp_user:erp_pass@db:5432/erp_db",
    )
    JWT_SECRET: str = os.getenv("JWT_SECRET", "CHANGE_ME_IN_PRODUCTION_MIN_32_CHARS")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24h

    SUPER_ADMIN_USERNAME: str = os.getenv("SUPER_ADMIN_USERNAME", "superAdmin")
    SUPER_ADMIN_PASSWORD: str = os.getenv("SUPER_ADMIN_PASSWORD", "Admin!@#2026")
    SUPER_ADMIN_EMAIL: str = os.getenv("SUPER_ADMIN_EMAIL", "admin@example.com")

    # dev | beta | prod | test
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "dev")
    SEED_DEMO_DATA: bool = os.getenv("SEED_DEMO_DATA", "false").lower() in ("1", "true", "yes")

    # Swappable providers: "mock" in dev/beta/test, real provider in prod
    PAYMENT_PROVIDER: str = os.getenv("PAYMENT_PROVIDER", "mock")
    ADMISSION_FEE_AMOUNT: float = float(os.getenv("ADMISSION_FEE_AMOUNT", "2500"))
    ADMISSION_FEE_CURRENCY: str = os.getenv("ADMISSION_FEE_CURRENCY", "INR")
    MOCK_GATEWAY_SECRET: str = os.getenv("MOCK_GATEWAY_SECRET", JWT_SECRET + ":mock-gateway")

    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "/app/uploads")
    RLS_ENABLED: bool = os.getenv("RLS_ENABLED", "false").lower() in ("1", "true", "yes")

    EMAIL_PROVIDER: str = os.getenv("EMAIL_PROVIDER", "mock")  # "mock" | "smtp"
    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM_EMAIL: str = os.getenv("SMTP_FROM_EMAIL", "noreply@example.com")
    SMTP_FROM_NAME: str = os.getenv("SMTP_FROM_NAME", "ERP Portal")
    SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes")

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() in ("prod", "production")


settings = Settings()
```

---

## 2. `backend/app/core/database.py` & `models/base.py`

```python
# backend/app/core/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False, future=True, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(
    bind=engine, class_=AsyncSession, expire_on_commit=False, autocommit=False, autoflush=False
)
Base = declarative_base()


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
```

```python
# backend/app/models/base.py
from datetime import datetime
from sqlalchemy import Column, DateTime, Boolean
from sqlalchemy.dialects.postgresql import UUID
from app.core.database import Base


class AuditMixin:
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by_user_id = Column(UUID(as_uuid=True), nullable=True)
    updated_by_user_id = Column(UUID(as_uuid=True), nullable=True)
    is_deleted = Column(Boolean, default=False, nullable=False)
```

---

## 3. `backend/app/core/security.py` (Python 3.12+/3.14-Safe Direct `bcrypt` + JWT)

> **Why direct `bcrypt` instead of `passlib`:** `passlib` breaks on newer `bcrypt >= 4.1` / Python 3.13+ due to removed `bcrypt.__about__`. Always call `bcrypt.checkpw` / `bcrypt.hashpw` directly.

```python
from datetime import datetime, timedelta
import secrets
import string
from typing import Any, Optional, Union
import bcrypt
import jwt
from app.core.config import settings


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def create_access_token(
    subject: Union[str, Any],
    expires_delta: Optional[timedelta] = None,
    extra_claims: Optional[dict] = None,
) -> str:
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode = {"exp": expire, "sub": str(subject)}
    if extra_claims:
        to_encode.update(extra_claims)
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.ALGORITHM])
    except jwt.PyJWTError:
        return None


decode_access_token = decode_token


def validate_password_strength(password: str) -> tuple[bool, str]:
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if len(password) > 128:
        return False, "Password must not exceed 128 characters."
    if not any(c.isupper() for c in password):
        return False, "Password must contain at least one uppercase letter."
    if not any(c.islower() for c in password):
        return False, "Password must contain at least one lowercase letter."
    if not any(c.isdigit() for c in password):
        return False, "Password must contain at least one digit."
    return True, ""


def generate_temp_password(length: int = 12) -> str:
    chars = string.ascii_letters + string.digits + "!@#$%^&*"
    while True:
        pwd = "".join(secrets.choice(chars) for _ in range(length))
        ok, _ = validate_password_strength(pwd)
        if ok and any(c in "!@#$%^&*" for c in pwd):
            return pwd
```

---

## 4. `backend/app/core/rls.py` & `migrations_rls.py` (`FORCE ROW LEVEL SECURITY`)

> **Critical Gotcha:** Without `FORCE ROW LEVEL SECURITY`, PostgreSQL's table owner (your app's DB user) silently bypasses all RLS policies! Also note `RLS_RBAC_TABLES`, which lets tenants read global `institute_id IS NULL` role rows while locking writes (`WITH CHECK`) strictly to their own `institute_id`.

```python
# backend/app/core/rls.py
from typing import Optional
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings


async def apply_rls_context(
    session: AsyncSession,
    *,
    institute_id: Optional[UUID] = None,
    bypass: bool = False,
    enabled: Optional[bool] = None,
) -> None:
    use_enabled = getattr(settings, "RLS_ENABLED", False) if enabled is None else enabled
    await session.execute(text("SELECT set_config('app.rls_enabled', :v, true)"), {"v": "on" if use_enabled else "off"})
    await session.execute(text("SELECT set_config('app.bypass_rls', :v, true)"), {"v": "on" if bypass else "off"})
    await session.execute(
        text("SELECT set_config('app.current_institute_id', :v, true)"),
        {"v": str(institute_id) if institute_id else ""},
    )
```

```python
# Policy builder in backend/app/core/migrations_rls.py
RLS_RBAC_TABLES = frozenset({"user_types", "user_type_permissions"})


def build_rls_policy_sql(table: str) -> str:
    using_clause = (
        """
        COALESCE(current_setting('app.bypass_rls', true), 'off') = 'on'
        OR COALESCE(current_setting('app.rls_enabled', true), 'off') <> 'on'
        OR institute_id IS NULL
        OR institute_id::text = NULLIF(current_setting('app.current_institute_id', true), '')
        """
        if table in RLS_RBAC_TABLES
        else """
        COALESCE(current_setting('app.bypass_rls', true), 'off') = 'on'
        OR COALESCE(current_setting('app.rls_enabled', true), 'off') <> 'on'
        OR (
            institute_id IS NOT NULL
            AND institute_id::text = NULLIF(current_setting('app.current_institute_id', true), '')
        )
        """
    )
    return f"""
    DO $$
    BEGIN
        IF to_regclass('public.{table}') IS NULL THEN RETURN; END IF;
        EXECUTE 'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY';
        EXECUTE 'ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY';
        IF EXISTS (
            SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = '{table}' AND policyname = 'tenant_isolation'
        ) THEN
            EXECUTE 'DROP POLICY tenant_isolation ON public.{table}';
        END IF;
        EXECUTE $p$
            CREATE POLICY tenant_isolation ON public.{table}
            FOR ALL
            USING ({using_clause})
            WITH CHECK (
                COALESCE(current_setting('app.bypass_rls', true), 'off') = 'on'
                OR COALESCE(current_setting('app.rls_enabled', true), 'off') <> 'on'
                OR (
                    institute_id IS NOT NULL
                    AND institute_id::text = NULLIF(current_setting('app.current_institute_id', true), '')
                )
            )
        $p$;
    END $$;
    """
```

---

## 5. Multi-Worker PostgreSQL Sliding-Window Rate Limiter (`services/rate_limit.py`)

```python
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def enforce_rate_limit(
    db: AsyncSession,
    bucket_key: str,
    max_hits: int,
    window_seconds: int = 60,
) -> None:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=window_seconds)
    row = (
        await db.execute(
            text(
                """
                INSERT INTO rate_limit_buckets (bucket_key, window_started_at, hit_count)
                VALUES (:key, :now, 1)
                ON CONFLICT (bucket_key) DO UPDATE
                SET hit_count = CASE
                        WHEN rate_limit_buckets.window_started_at < :cutoff THEN 1
                        ELSE rate_limit_buckets.hit_count + 1
                    END,
                    window_started_at = CASE
                        WHEN rate_limit_buckets.window_started_at < :cutoff THEN :now
                        ELSE rate_limit_buckets.window_started_at
                    END
                RETURNING hit_count
                """
            ),
            {"key": bucket_key, "now": now, "cutoff": cutoff},
        )
    ).scalar_one()
    if int(row) > max_hits:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Please retry shortly.")
```

---

## 6. Swappable Mock / SMTP Email Service (`services/email_service.py`)

- When `EMAIL_PROVIDER="mock"`, pushes `{to, subject, text, html, otp_code, sent_at}` into `deque(maxlen=100)` so unit/integration tests read `get_recent_mock_emails()` deterministically with zero external calls.
- When `EMAIL_PROVIDER="smtp"`, executes `smtplib.SMTP` + `starttls()` inside `await asyncio.to_thread(_send_via_smtp_sync, ...)` so the FastAPI event loop never blocks.

---

## 7. Pytest + `asyncpg` Session-Loop Test Harness (`backend/tests/conftest.py`)

> **Critical `asyncpg` Fix:** Without `scope="session"` on `anyio_backend`, Pytest creates a new asyncio event loop per test while SQLAlchemy's global `engine` pool remains bound to Test #1's closed loop!

```python
import os
import tempfile

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://erp_user:erp_pass@localhost:5433/erp_test"
)
if not TEST_DB_URL.rsplit("/", 1)[-1].endswith("_test"):
    raise RuntimeError(f"Refusing to wipe non-test database: {TEST_DB_URL}")

os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["PAYMENT_PROVIDER"] = "mock"
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="erp_uploads_test_")

import httpx
import pytest
from sqlalchemy import text


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
async def seeded(anyio_backend):
    from app.core.database import engine
    from app.core.migrations import migrate_up
    from app.core.seed import seed_data

    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    await seed_data()
    await migrate_up()
    yield
    await engine.dispose()


@pytest.fixture(scope="session")
async def client(seeded):
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", timeout=60) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_login_rate_limiter():
    """Prevents brute-force rate-limit tests from poisoning subsequent login tests."""
    from app.routers import auth
    auth._failed_attempts.clear()
    yield
    auth._failed_attempts.clear()
```
