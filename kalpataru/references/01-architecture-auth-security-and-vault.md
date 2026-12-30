# Ref 01 — Core Architecture, Admin Auth, Security Hardening & Encrypted Bank Vault

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Starter Code:** [backend-auth-security-and-vault-pack.md](../templates/backend-auth-security-and-vault-pack.md)

---

## 1. Integer-Paise Monetary Model & Hybrid Finance Architecture

- **Zero Floating-Point Money:** Every monetary column across `categories`, `registrations`, `published_forms`, `form_registrations`, `registration_payment_attempts`, `form_payment_attempts`, and `payment_transactions` stores **integer paise** (`100` paise = `₹1.00`). Boundary formatting uses `Decimal` (`ROUND_HALF_UP`) on the backend and integer arithmetic (`Math.floor(paise / 100)`, `parseDecimalHundredths`) on the frontend.
- **Hybrid Collection Modes (`PaymentMethod` & `SettlementStatus`):**

| `payment_method` | Initiator | Reference Rules | Initial `settlement_status` | Organizer Net Settlement (`net_amount_paise`) |
| :--- | :--- | :--- | :--- | :--- |
| `EASEBUZZ` | Public Checkout | `txnid` + `easepayid` | `UNSETTLED` | `fee_paise` (`100%` when `fee_bearer=='PAYER'`; `fee_paise - gateway_fee_paise` when `'MERCHANT'`) |
| `DIRECT_BANK` | Admin Walk-In / Unpaid Row | UTR / Bank Ref required (`>=4` chars) | `SETTLED_TO_BANK` | `fee_paise` (`gateway_fee_paise = 0`) |
| `DIRECT_UPI` | Admin Walk-In / Unpaid Row | UPI RRN / Ref required (`>=4` chars) | `SETTLED_TO_BANK` | `fee_paise` (`gateway_fee_paise = 0`) |
| `CASH` | Admin Walk-In / Unpaid Row | Optional desk receipt ref | `PENDING_DEPOSIT` | `fee_paise` → `POST /{uuid}/settlement` or `/finance/settle-batch` stamps `SETTLED_TO_BANK` |
| `CHEQUE` | Admin Walk-In / Unpaid Row | Cheque number required (`>=4` chars) | `PENDING_DEPOSIT` | `fee_paise` → `POST /{uuid}/settlement` or `/finance/settle-batch` stamps `SETTLED_TO_BANK` |

---

## 2. Fail-Fast Environment & Startup Validation (`backend/app/config.py`)

`Settings` (`pydantic-settings`) validates security invariants **before** FastAPI binds a socket:

| Environment (`APP_ENV`) | Enforced Startup & Runtime Behaviour |
| :--- | :--- |
| **`production`** | **Refuses startup** (`ValueError`) if `PAYMENT_MODE != 'live'`, `EASEBUZZ_ENV != 'prod'`, `COOKIE_SECURE == False`, `JWT_SECRET < 32` chars, `ADMIN_PASSWORD < 10` chars, or any secret/URL contains `CHANGE_ME` / `REPLACE_ME` / `example`. Hides `/api/docs`, `/api/redoc`, and `/api/openapi.json`. |
| **`staging`** | Hides Swagger/OpenAPI docs (`docs_enabled = False`) and auto-enables `Secure` cookies when `PUBLIC_BASE_URL` uses `https://`, while allowing Easebuzz `test` sandbox or `mock` checkout on Beta servers. |
| **`development` / `test`** | Enables OpenAPI docs (`development`), allows `PAYMENT_MODE=mock` (`/api/v1/payments/mock-sign`), and runs isolated transactional Pytest fixtures (`test`). |

---

## 3. Admin Authentication, Double-Submit CSRF & Security Headers (`security.py`, `main.py`, `nginx.conf`)

Admin endpoints (`/api/v1/admin/*`) never store bearer tokens in `localStorage`. Instead, they enforce a **4-layer cookie + header defense**:

| Defense Layer | Exact Mechanism in `security.py` & `main.py` |
| :--- | :--- |
| **1. Constant-Time Argon2id** | `PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)`. Unknown admin emails still run `verify(_DUMMY_PASSWORD_HASH, password)` so login latency never leaks valid admin accounts. Automatic `check_needs_rehash` upgrades parameters on login. |
| **2. `HttpOnly` JWT Cookie** | `kpl_admin_session` (`HttpOnly=True`, `SameSite=Strict`, `Path=/`, `Max-Age=28800` / 8h). Signed with `HS256` (`sub`, `email`, `iat`, `exp`, `iss="kpl2026"`). |
| **3. Double-Submit CSRF** | Readable `kpl_csrf_token` cookie (`secrets.token_urlsafe(32)`, `SameSite=Strict`) must match request header `X-CSRF-Token` via `hmac.compare_digest` on every `POST`/`PUT`/`PATCH`/`DELETE`. |
| **4. Origin + `Sec-Fetch-Site`** | `verify_request_origin()` parses `Origin` (fallback `Referer`) against `allowed_origins` + reverse-proxy-aware `X-Forwarded-Proto`/`Host` (trusted **only** when `request.client.host` is in `TRUSTED_PROXY_IPS`). ASGI middleware also rejects `Sec-Fetch-Site: cross-site` on all state-changing `/api/v1/admin/*` routes (`403`). |

### Production HTTP Security Headers (`main.py` & `frontend/nginx.conf`)
- **`Content-Security-Policy`:** `default-src 'self'; script-src 'self' https://ebz-static.s3.ap-south-1.amazonaws.com; frame-src 'self' https://pay.easebuzz.in https://testpay.easebuzz.in; connect-src 'self' https://pay.easebuzz.in https://testpay.easebuzz.in; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; frame-ancestors 'none'; base-uri 'self'` (zero stale third-party gateway scripts).
- **Hardening Headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(self), microphone=(), geolocation=()`, plus Nginx `$forwarded_proto` preservation so upstream HTTPS termination is never downgraded to `http`.

---

## 4. Multi-Worker Rate Limiting, Lockouts, Body Limits & Idempotency

1. **IP-Scoped Admin Lockout (Zero Email-DoS):** `security_rate_events` tracks two rolling `15m` windows in PostgreSQL across all Uvicorn workers:
   - `admin_login_pair:{email}:{ip}` → max **5** failed attempts / 15 min (`429`).
   - `admin_login_ip:{ip}` → max **15** failed attempts / 15 min (`429`).
   - Scoping by `(email, ip)` prevents an attacker on `203.0.113.10` from locking out the legitimate admin logging in from `203.0.113.20`. Cleared on successful login.
2. **SlowAPI + Per-Mobile DB Throttle:** `SlowAPI` enforces IP limits (`/create-order` `20/min`, `/verify` `30/min`, `/photos/upload` `15/min`, `/unlock-receipt` `5/min`, `/recover` `8/min`, `/phone/check` `45/min`), backed by DB bucket `order_mobile:{mobile}` (`8` orders / `10m`) so rotating IPs cannot spam orders against one phone.
3. **Chunked-Safe `StreamingBodyLimitMiddleware`:** Pure ASGI wrapper counts raw `http.request` body chunks **without** trusting `Content-Length`, aborting with `413 Payload Too Large` at `max_bytes + 1` (`1 MB` JSON, `10 MB` `/photos/upload` & `/id-cards/upload`).
4. **DB `Idempotency-Key`, Optional Cloudflare Turnstile & Bot Honeypot:** Public `/create-order` accepts `Idempotency-Key` (`8..128` chars), storing `(scope, key, payload_hash, response_body, expires_at=+15m)` in `api_idempotency_keys`. Exact retries replay the cached order (`200`); mutated payloads with the same key return `409`. Optional `TURNSTILE_SECRET_KEY` enables server-side Siteverify when configured, and hidden honeypot field `website` rejects bots (`400`) before touching the DB.

---

## 5. Encrypted Treasury Bank Vault (`services/vault.py` & `models/finance_settings.py`)

Sensitive treasury payout details (`account_number_encrypted`, `upi_id_encrypted`) and minor age-proof documents (`registration_id_cards.encrypted_data`) are encrypted at rest via dedicated `HKDF-SHA256` subkeys:

```text
BANK_VAULT_ENCRYPTION_KEY (or JWT_SECRET)
   ├── HKDF-SHA256(salt="kpl2026-bank-vault-hkdf-salt-v1", info="kpl2026-finance-settings-aes256gcm")
   │     └── Treasury Strings: "v1:" + urlsafe_b64(12B_nonce || ciphertext || 16B_tag), AAD="kpl2026:finance_settings:v1"
   └── HKDF-SHA256(salt="kpl2027-kalpataru-aura-child-id-card-salt-v1", info="kpl2027-child-id-card-aes256gcm-key-v1")
         └── Child ID Blobs:   12B_nonce + ciphertext + 16B_tag,                        AAD="kpl2027:registration_id_card:v1"
```

- **Masked Read vs Step-Up Reveal:** `GET /api/v1/admin/finance/settings` returns only masked values (`•••• 4321`, `ka••••@okicici`). Viewing full credentials requires `POST /api/v1/admin/finance/bank-reveal` with `{ "current_password": "..." }` + valid CSRF, which re-verifies Argon2id and writes an `ADMIN_REVEAL_BANK_VAULT` row to `audit_logs`.

---

## 6. Anti-IDOR Public Endpoints, Draft Hijack Guard & Zero-PII Logging

- **Opaque UUIDv4 + Signed Receipt PDF Gate:** Public routes (`/api/v1/registrations/{uuid}`) never expose integer PKs or raw phone numbers (`mobile_masked` only). Downloading `/receipt.pdf` requires either:
  1. Short-lived HMAC token `token={exp_ts}.{hmac_sha256(jwt_secret, "receipt-pdf-v1:{uuid}:{exp_ts}")[:32]}` (`15m` TTL), OR
  2. Browser-bound `HttpOnly` cookie `kpl_receipt_access` (`SameSite=Lax`, `2h` TTL) minted on payment verification, `POST /{uuid}/unlock-receipt` (`mobile_last4` matching player, father, or mother mobile), or `POST /registrations/recover` (`category_slug + mobile + flat_no`).
- **Pending-Order Hijack Protection:** `POST /create-order` sets `HttpOnly` cookie `kpl_draft_session` and stores `SHA-256(token)` on `registrations.draft_session_token_hash`. A different browser session attempting to overwrite an active `<30m` `PENDING` registration for the same `(category, mobile, name)` is blocked with `409 Conflict`.
- **PII Log Redaction + Audit Sanitizer (`logging_config.py`, `services/audit.py`):**
  - `PiiRedactingFilter` scrubs Indian mobiles (`+91••••••1234`), emails (`r•••@domain`), IFSCs (`HDFC0••••••`), and 9–18 digit bank numbers across `record.msg` and `record.args`.
  - `sanitize_request_id()` validates incoming `X-Request-ID` headers (`UUID` format), replacing malformed/injected strings with a fresh `UUIDv4`.
  - `record_audit_log()` recursively scrubs keys matching `password|token|secret|jwt|csrf|signature` before persisting `audit_logs` (`ADMIN_LOGIN`, `ADMIN_REVEAL_BANK_VAULT`, `ADMIN_VIEW_CHILD_ID_CARD`, `ADMIN_PHOTO_ELIGIBILITY_OVERRIDE`, `DUPLICATE_PAYMENT_DETECTED`, `DIRECT_REGISTRATION_CREATED`, `SETTLEMENT_MARKED`).
