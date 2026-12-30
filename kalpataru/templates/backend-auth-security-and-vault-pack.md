# Template Pack 1 — Backend Auth, CSRF, Fail-Fast Config, Bank Vault, PII Logger & Counters

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Reference:** [01-architecture-auth-security-and-vault.md](../references/01-architecture-auth-security-and-vault.md)

Drop-in FastAPI core security, configuration, `AES-256-GCM` Bank/ID Vault, PII-redacting logger, and `SELECT ... FOR UPDATE` gapless counter primitives.

---

## 1. `backend/app/config.py` — Fail-Fast `staging` / `production` Settings

```python
from functools import lru_cache
from typing import Literal
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_MARKERS = ("change_me", "replace_me", "changeme", "example")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "staging", "production", "test"] = "development"
    database_url: str = "postgresql+asyncpg://app:app@localhost:5432/portal"
    public_base_url: str = "http://localhost:8080"
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    trusted_proxy_ips: str = "127.0.0.1,::1"

    payment_mode: Literal["mock", "live"] = "mock"
    payment_gateway: Literal["auto", "easebuzz", "mock"] = "auto"
    easebuzz_key: str = ""
    easebuzz_salt: str = ""
    easebuzz_env: Literal["test", "prod"] = "test"
    easebuzz_enable_splits: bool = False
    easebuzz_lock_payment_mode: bool = True

    admin_email: str = "admin@portal.org"
    admin_password: str = "DevOnlyPassword2027!"
    jwt_secret: str = Field(default="dev-only-jwt-secret-key-minimum-32-chars")
    bank_vault_encryption_key: str = ""
    cookie_secure: bool = False
    session_ttl_seconds: int = 28_800
    max_json_body_bytes: int = 1_048_576
    max_upload_body_bytes: int = 10_485_760

    @property
    def docs_enabled(self) -> bool:
        return self.app_env in ("development", "test")

    @property
    def effective_cookie_secure(self) -> bool:
        return self.cookie_secure or self.public_base_url.startswith("https://")

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> "Settings":
        if self.app_env == "production":
            if self.payment_mode != "live" or self.easebuzz_env != "prod":
                raise ValueError("production requires PAYMENT_MODE=live and EASEBUZZ_ENV=prod")
            if not self.cookie_secure:
                raise ValueError("production requires COOKIE_SECURE=true")
            if len(self.jwt_secret) < 32 or len(self.admin_password) < 10:
                raise ValueError("production requires JWT_SECRET>=32 and ADMIN_PASSWORD>=10 chars")
            for name, val in (
                ("JWT_SECRET", self.jwt_secret),
                ("ADMIN_PASSWORD", self.admin_password),
                ("EASEBUZZ_KEY", self.easebuzz_key),
                ("EASEBUZZ_SALT", self.easebuzz_salt),
                ("PUBLIC_BASE_URL", self.public_base_url),
            ):
                low = (val or "").strip().lower()
                if not low or any(m in low for m in _INSECURE_MARKERS):
                    raise ValueError(f"production refuses missing/placeholder {name}")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

---

## 2. `backend/app/security.py` — Argon2id, `HttpOnly` JWT, Double-Submit CSRF & Receipt HMAC

```python
from datetime import UTC, datetime, timedelta
import hashlib, hmac, secrets
from urllib.parse import urlparse
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from fastapi import Depends, HTTPException, Request, Response, status
import jwt
from app.config import get_settings

SESSION_COOKIE = "kpl_admin_session"
CSRF_COOKIE = "kpl_csrf_token"
RECEIPT_COOKIE = "kpl_receipt_access"

_ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
_DUMMY_HASH = _ph.hash("constant-time-dummy-password-guard")


def hash_password(plain: str) -> str:
    return _ph.hash(plain)


def verify_password_constant_time(stored_hash: str | None, candidate: str) -> tuple[bool, bool]:
    target = stored_hash if stored_hash else _DUMMY_HASH
    try:
        ok = _ph.verify(target, candidate)
        return (bool(stored_hash and ok), _ph.check_needs_rehash(target) if stored_hash else False)
    except (VerifyMismatchError, VerificationError):
        return (False, False)


def issue_admin_cookies(response: Response, admin_id: int, email: str) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    token = jwt.encode(
        {"sub": str(admin_id), "email": email, "iat": now, "exp": now + timedelta(seconds=s.session_ttl_seconds), "iss": "kpl2026"},
        s.jwt_secret,
        algorithm="HS256",
    )
    csrf = secrets.token_urlsafe(32)
    response.set_cookie(SESSION_COOKIE, token, max_age=s.session_ttl_seconds, httponly=True, secure=s.effective_cookie_secure, samesite="strict", path="/")
    response.set_cookie(CSRF_COOKIE, csrf, max_age=s.session_ttl_seconds, httponly=False, secure=s.effective_cookie_secure, samesite="strict", path="/")
    return csrf


def verify_origin_and_csrf(request: Request) -> None:
    s = get_settings()
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Cross-site state mutation blocked.")
        origin = request.headers.get("origin") or request.headers.get("referer")
        if origin:
            parsed = urlparse(origin)
            origin_base = f"{parsed.scheme}://{parsed.netloc}".lower()
            allowed = {o.strip().lower() for o in s.cors_origins.split(",") if o.strip()}
            allowed.add(s.public_base_url.rstrip("/").lower())
            if origin_base not in allowed:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Untrusted request Origin.")
        cookie_csrf = request.cookies.get(CSRF_COOKIE, "")
        header_csrf = request.headers.get("X-CSRF-Token", "")
        if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token missing or invalid.")


def require_admin_claims(request: Request) -> dict:
    verify_origin_and_csrf(request)
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Admin session required.")
    try:
        return jwt.decode(raw, get_settings().jwt_secret, algorithms=["HS256"], issuer="kpl2026")
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session.") from exc


def create_receipt_access_token(entity_uuid: str, ttl_seconds: int = 900) -> str:
    exp = int(datetime.now(UTC).timestamp()) + ttl_seconds
    msg = f"receipt-pdf-v1:{entity_uuid}:{exp}".encode()
    sig = hmac.new(get_settings().jwt_secret.encode(), msg, hashlib.sha256).hexdigest()[:32]
    return f"{exp}.{sig}"


def verify_receipt_access_token(entity_uuid: str, token: str | None) -> bool:
    if not token or "." not in token:
        return False
    exp_str, sig = token.split(".", 1)
    if not exp_str.isdigit() or int(exp_str) < int(datetime.now(UTC).timestamp()):
        return False
    msg = f"receipt-pdf-v1:{entity_uuid}:{exp_str}".encode()
    expected = hmac.new(get_settings().jwt_secret.encode(), msg, hashlib.sha256).hexdigest()[:32]
    return hmac.compare_digest(sig, expected)
```

---

## 3. `StreamingBodyLimitMiddleware` — Chunked-Transfer Safe Body Cap

```python
import json
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class StreamingBodyLimitMiddleware:
    """Aborts chunked or Content-Length bodies at max_bytes + 1 with HTTP 413."""

    def __init__(self, app: ASGIApp, json_limit: int = 1_048_576, upload_limit: int = 10_485_760):
        self.app = app
        self.json_limit = json_limit
        self.upload_limit = upload_limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        limit = self.upload_limit if ("/photos/upload" in path or "/id-cards/upload" in path) else self.json_limit
        seen = 0

        async def limited_receive() -> Message:
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > limit:
                    raise OverflowError("Request payload exceeds maximum allowed size.")
            return msg

        try:
            await self.app(scope, limited_receive, send)
        except OverflowError:
            body = json.dumps({"detail": "Payload too large."}).encode()
            await send({"type": "http.response.start", "status": 413, "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
```

---

## 4. `backend/app/services/vault.py` — `HKDF-SHA256` + `AES-256-GCM` Vault

```python
import base64, os
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from app.config import get_settings

_SALT = b"kpl2026-bank-vault-hkdf-salt-v1"
_INFO = b"kpl2026-finance-settings-aes256gcm"
_BANK_AAD = b"kpl2026:finance_settings:v1"
_IDCARD_AAD = b"kpl2026:child_id_card:v1"


def _derive_key() -> bytes:
    s = get_settings()
    material = (s.bank_vault_encryption_key or s.jwt_secret).encode("utf-8")
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=_SALT, info=_INFO).derive(material)


def encrypt_vault_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    nonce = os.urandom(12)
    ct = AESGCM(_derive_key()).encrypt(nonce, plaintext.encode("utf-8"), _BANK_AAD)
    return "v1:" + base64.urlsafe_b64encode(nonce + ct).decode("ascii")


def decrypt_vault_secret(token: str) -> str:
    if not token or not token.startswith("v1:"):
        return ""
    raw = base64.urlsafe_b64decode(token[3:].encode("ascii"))
    return AESGCM(_derive_key()).decrypt(raw[:12], raw[12:], _BANK_AAD).decode("utf-8")


def encrypt_vault_bytes(data: bytes, aad: bytes = _IDCARD_AAD) -> bytes:
    nonce = os.urandom(12)
    return b"v1:" + nonce + AESGCM(_derive_key()).encrypt(nonce, data, aad)


def decrypt_vault_bytes(blob: bytes, aad: bytes = _IDCARD_AAD) -> bytes:
    if not blob.startswith(b"v1:") or len(blob) < 31:
        raise ValueError("Malformed encrypted vault blob")
    return AESGCM(_derive_key()).decrypt(blob[3:15], blob[15:], aad)


def mask_account_number(acc: str) -> str:
    clean = acc.strip()
    return f"•••• {clean[-4:]}" if len(clean) >= 4 else ("••••" if clean else "")
```

---

## 5. `PiiRedactingFilter` & Gapless `SELECT ... FOR UPDATE` Counter Helper

```python
import logging, re, uuid
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

_MOBILE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?([6-9]\d{5})(\d{4})(?!\d)")
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_IFSC_RE = re.compile(r"\b([A-Z]{4}0)[A-Z0-9]{6}\b")
_REQ_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def redact_pii(text: str) -> str:
    text = _MOBILE_RE.sub(r"+91••••••\2", text)
    text = _EMAIL_RE.sub(r"\1•••@\2", text)
    return _IFSC_RE.sub(r"\1••••••", text)


class PiiRedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_pii(record.msg)
        if record.args:
            record.args = tuple(redact_pii(a) if isinstance(a, str) else a for a in record.args) if isinstance(record.args, tuple) else record.args
        return True


def sanitize_request_id(header_val: str | None) -> str:
    if header_val and _REQ_ID_RE.match(header_val.strip()):
        try:
            return str(uuid.UUID(header_val.strip()))
        except ValueError:
            pass
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class Counter(Base):
    __tablename__ = "counters"
    name: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[int] = mapped_column(nullable=False)


async def allocate_next_counter(db: AsyncSession, name: str, initial_last_value: int = 0) -> int:
    """Race-proof gapless sequence allocator (e.g. name='receipt_no', initial_last_value=1200 -> 1201)."""
    await db.execute(
        pg_insert(Counter).values(name=name, value=initial_last_value).on_conflict_do_nothing(index_elements=["name"])
    )
    row = (await db.execute(select(Counter).where(Counter.name == name).with_for_update())).scalar_one()
    row.value += 1
    await db.flush()
    return row.value
```
