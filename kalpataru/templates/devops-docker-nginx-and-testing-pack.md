# Template Pack 6 — Docker Compose, Non-Root Dockerfiles, Nginx Easebuzz CSP & Pytest Harness

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Asset Bootstrapper:** [../scripts/bootstrap-assets.py](../scripts/bootstrap-assets.py) • **Related Refs:** [Ref 01 — Architecture & Security](../references/01-architecture-auth-security-and-vault.md) • [Ref 06 — Schema & Postmortems](../references/06-complete-schema-and-issues-fixes-postmortem.md)

---

## 0. Exact Dependency Manifests (`requirements.txt`, `package.json` & `vite.config.ts`)

> **Critical Pinning Rule:** Always use `@tailwindcss/vite` (`^4.0.9`) without legacy Tailwind v3 `tailwind.config.js`/`postcss.config.js` so `@import "tailwindcss";` + `@theme` in `index.css` compiles cleanly.

```txt
# backend/requirements.txt
fastapi==0.115.12
uvicorn[standard]==0.34.0
sqlalchemy[asyncio]==2.0.38
asyncpg==0.30.0
alembic==1.14.1
pydantic==2.10.6
pydantic-settings==2.8.1
email-validator==2.2.0
PyJWT==2.10.1
argon2-cffi==23.1.0
slowapi==0.1.9
qrcode[pil]==8.0
reportlab==4.3.1
Pillow==11.1.0
python-multipart==0.0.20
cryptography==44.0.2
setuptools==75.8.0
opencv-python-headless==4.11.0.86
onnxruntime==1.32.0
httpx==0.28.1
pypdf==5.3.1
```

```json
{
  "name": "onfees-portal-frontend",
  "private": true,
  "version": "1.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview",
    "typecheck": "tsc -b --noEmit",
    "test:e2e": "playwright test"
  },
  "dependencies": {
    "@fontsource/jetbrains-mono": "^5.2.5",
    "@fontsource/plus-jakarta-sans": "^5.2.5",
    "@hookform/resolvers": "^4.1.3",
    "@tanstack/react-query": "^5.66.9",
    "react": "^19.0.0",
    "react-dom": "^19.0.0",
    "react-hook-form": "^7.54.2",
    "react-router-dom": "^7.2.0",
    "zod": "^3.24.2"
  },
  "devDependencies": {
    "@playwright/test": "^1.50.1",
    "@tailwindcss/vite": "^4.0.9",
    "@types/node": "^22.13.5",
    "@types/react": "^19.0.10",
    "@types/react-dom": "^19.0.4",
    "@vitejs/plugin-react": "^4.3.4",
    "tailwindcss": "^4.0.9",
    "typescript": "^5.7.3",
    "vite": "^6.2.0"
  }
}
```

```typescript
// frontend/vite.config.ts
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    target: 'es2022',
    sourcemap: false,
    assetsInlineLimit: 0,
  },
});
```

---

## 1. `docker-compose.yml` — PostgreSQL 16 + FastAPI + Unprivileged Nginx (`:8080`)

```yaml
services:
  db:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-kpl2026}
      POSTGRES_USER: ${POSTGRES_USER:-kpl_user}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-kpl_dev_password_change_me}
    ports:
      - "${POSTGRES_PORT:-5432}:5432"
    volumes:
      - kpl_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-kpl_user} -d ${POSTGRES_DB:-kpl2026}"]
      interval: 5s
      timeout: 5s
      retries: 10

  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    restart: unless-stopped
    depends_on:
      db:
        condition: service_healthy
    environment:
      APP_ENV: ${APP_ENV:-development}
      DATABASE_URL: ${DATABASE_URL:-postgresql+asyncpg://kpl_user:kpl_dev_password_change_me@db:5432/kpl2026}
      PUBLIC_BASE_URL: ${PUBLIC_BASE_URL:-http://localhost:5173}
      CORS_ORIGINS: ${CORS_ORIGINS:-http://localhost:5173,http://localhost:8080}
      PAYMENT_MODE: ${PAYMENT_MODE:-mock}
      PAYMENT_GATEWAY: ${PAYMENT_GATEWAY:-auto}
      EASEBUZZ_KEY: ${EASEBUZZ_KEY:-}
      EASEBUZZ_SALT: ${EASEBUZZ_SALT:-}
      EASEBUZZ_ENV: ${EASEBUZZ_ENV:-test}
      EASEBUZZ_SUBMERCHANT_ORGANIZER_LABEL: ${EASEBUZZ_SUBMERCHANT_ORGANIZER_LABEL:-kalpataru_organizer}
      EASEBUZZ_SUBMERCHANT_PLATFORM_LABEL: ${EASEBUZZ_SUBMERCHANT_PLATFORM_LABEL:-onfees_convenience}
      MOCK_PAYMENT_SECRET: ${MOCK_PAYMENT_SECRET:-dev-mock-hmac-secret-do-not-use-in-prod-32chars}
      PAYMENT_TXNID_PREFIX: ${PAYMENT_TXNID_PREFIX:-KPL26}
      ENFORCE_PAYMENT_MODE_LOCK: ${ENFORCE_PAYMENT_MODE_LOCK:-true}
      PENDING_ORDER_TTL_MINUTES: ${PENDING_ORDER_TTL_MINUTES:-30}
      ADMIN_EMAIL: ${ADMIN_EMAIL:-admin@kpl2026.local}
      ADMIN_PASSWORD: ${ADMIN_PASSWORD:-CHANGE_ME_AdminPass2026!}
      JWT_SECRET: ${JWT_SECRET:-CHANGE_ME_replace_with_at_least_32_random_characters_in_prod}
      BANK_VAULT_ENCRYPTION_KEY: ${BANK_VAULT_ENCRYPTION_KEY:-}
      COOKIE_SECURE: ${COOKIE_SECURE:-}
      TRUSTED_PROXIES: ${TRUSTED_PROXIES:-127.0.0.1,172.16.0.0/12,10.0.0.0/8,192.168.0.0/16}
      RECEIPT_TOKEN_TTL_SECONDS: ${RECEIPT_TOKEN_TTL_SECONDS:-900}
      TURNSTILE_SECRET_KEY: ${TURNSTILE_SECRET_KEY:-}
      MAX_JSON_BODY_BYTES: ${MAX_JSON_BODY_BYTES:-1048576}
      MAX_REQUEST_BODY_BYTES: ${MAX_REQUEST_BODY_BYTES:-10485760}
    ports:
      - "${BACKEND_PORT:-8000}:8000"
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"]
      interval: 10s
      timeout: 5s
      start_period: 20s
      retries: 6

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    restart: unless-stopped
    depends_on:
      backend:
        condition: service_healthy
    ports:
      - "${FRONTEND_PORT:-5173}:8080"
    healthcheck:
      test: ["CMD", "wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
      interval: 10s
      timeout: 5s
      start_period: 10s
      retries: 5

volumes:
  kpl_pgdata:
```

---

## 2. Non-Root `backend/Dockerfile` & CRLF-Safe `entrypoint.sh`

```dockerfile
FROM python:3.12-slim AS builder
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
RUN pip install --prefer-binary --retries 10 --timeout 60 -r requirements.txt

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/opt/venv/bin:$PATH"
RUN groupadd --system --gid 1001 kpl && useradd --system --uid 1001 --gid kpl --create-home kpl
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
# Strip Windows CRLF so Docker builds on Windows hosts never fail with '/bin/sh^M: bad interpreter'
RUN sed -i 's/\r$//' /app/app/scripts/entrypoint.sh \
    && chmod +x /app/app/scripts/entrypoint.sh \
    && chown -R kpl:kpl /app
USER kpl
EXPOSE 8000
ENTRYPOINT ["/app/app/scripts/entrypoint.sh"]
```

```sh
#!/bin/sh
set -eu
echo "[entrypoint] Running Alembic migrations..."
alembic upgrade head
echo "[entrypoint] Running idempotent seed..."
python -m app.seed
echo "[entrypoint] Starting Uvicorn..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
```

---

## 3. Unprivileged `frontend/Dockerfile` & `frontend/nginx.conf` (`$forwarded_proto` + Easebuzz CSP)

```dockerfile
FROM node:22-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY tsconfig.json tsconfig.app.json tsconfig.node.json vite.config.ts index.html ./
COPY src ./src
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=5 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
```

```nginx
# Preserve upstream TLS scheme (https) when behind host Nginx / ALB / Cloudflare
map $http_x_forwarded_proto $forwarded_proto {
    default $http_x_forwarded_proto;
    ""      $scheme;
}

server {
    listen 8080;
    server_name _;
    server_tokens off;
    client_max_body_size 10m;

    root /usr/share/nginx/html;
    index index.html;

    location = /healthz {
        access_log off;
        add_header Content-Type text/plain;
        return 200 "ok\n";
    }

    # Same-origin API proxy keeps HttpOnly + SameSite=Strict admin cookies first-party
    location /api/ {
        proxy_pass http://backend:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $forwarded_proto;
        proxy_set_header X-Forwarded-Host $http_host;
        proxy_read_timeout 60s;
    }

    location /assets/ {
        expires 30d;
        add_header Cache-Control "public, immutable" always;
        add_header X-Content-Type-Options "nosniff" always;
        try_files $uri =404;
    }

    location / {
        add_header Content-Security-Policy "default-src 'self'; script-src 'self' https://ebz-static.s3.ap-south-1.amazonaws.com; frame-src https://pay.easebuzz.in https://testpay.easebuzz.in; connect-src 'self' https://pay.easebuzz.in https://testpay.easebuzz.in; img-src 'self' data: blob: https://ebz-static.s3.ap-south-1.amazonaws.com; style-src 'self' 'unsafe-inline' https://ebz-static.s3.ap-south-1.amazonaws.com; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self' https://pay.easebuzz.in https://testpay.easebuzz.in; frame-ancestors 'none'" always;
        add_header X-Frame-Options "DENY" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "strict-origin-when-cross-origin" always;
        add_header Permissions-Policy 'camera=(self), microphone=(), geolocation=(), payment=(self "https://pay.easebuzz.in" "https://testpay.easebuzz.in")' always;
        add_header Cache-Control "no-cache" always;
        try_files $uri $uri/ /index.html;
    }
}
```

---

## 4. `backend/tests/conftest.py` — Isolated `_test` Postgres Harness & Orthogonal `dHash` Fixtures

> **Gotcha Prevented:** Synthetic solid-color test images produce `dhash_64 == 0` across every player, triggering false perceptual-duplicate (`Hamming <= 6`) rejections in multi-player tests! Pre-seed orthogonal 64-bit hashes (`Hamming >= 32` apart) for non-vision money/concurrency tests.

```python
import asyncio, os, uuid
import asyncpg, pytest, pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://kpl_user:kpl_dev_password_change_me@localhost:5432/kpl2026_test",
)
os.environ.update({
    "APP_ENV": "test",
    "DATABASE_URL": TEST_DB_URL,
    "PAYMENT_MODE": "mock",
    "JWT_SECRET": "test-jwt-secret-key-must-be-at-least-32-chars-long",
    "COOKIE_SECURE": "false",
    "RATE_LIMIT_ENABLED": "false",
})

# 12 orthogonal 64-bit hex hashes (pairwise Hamming distance >= 32, never colliding under <= 6 threshold)
ORTHOGONAL_DHASHES_HEX = [
    "0000000000000000", "ffffffffffffffff", "0f0f0f0f0f0f0f0f", "f0f0f0f0f0f0f0f0",
    "3333333333333333", "cccccccccccccccc", "5555555555555555", "aaaaaaaaaaaaaaaa",
    "00ff00ff00ff00ff", "ff00ff00ff00ff00", "0000ffff0000ffff", "ffff0000ffff0000",
]


async def ensure_test_database_exists(url: str) -> None:
    raw = url.replace("postgresql+asyncpg://", "postgresql://")
    db_name = raw.rsplit("/", 1)[-1].split("?")[0]
    assert db_name.endswith("_test"), f"Refusing destructive test run on non-_test DB: {db_name}"
    conn = await asyncpg.connect(raw.rsplit("/", 1)[0] + "/postgres")
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", db_name):
            await conn.execute(f'CREATE DATABASE "{db_name.replace(chr(34), chr(34)*2)}"')
    finally:
        await conn.close()


@pytest_asyncio.fixture
async def session_factory():
    """NullPool engine bound strictly to the active test's event loop (zero cross-loop asyncpg errors)."""
    engine = create_async_engine(TEST_DB_URL, poolclass=NullPool, echo=False)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
    try:
        yield factory
    finally:
        await engine.dispose()
```
