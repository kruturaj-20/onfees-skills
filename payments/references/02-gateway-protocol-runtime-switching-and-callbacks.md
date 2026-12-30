# Payment Ref 02 — Gateway Protocol, Easebuzz Crypto, Runtime Mock/Beta/Prod Switcher, Key Isolation & Callbacks

> **Back to Payments Master:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Starter Code:** [backend-payment-engine-complete-pack.md](../templates/backend-payment-engine-complete-pack.md)

---

## 1. Pluggable `PaymentGatewayAdapter` Architecture

Keep business services (`services/payments.py`, `payment_engine/service.py`) decoupled from vendor SDKs behind a 3-method async ABC (`gateways/base.py`):

| Method | Input DTO | Output DTO | Purpose |
| :--- | :--- | :--- | :--- |
| `initiate_payment(req, **runtime_overrides)` | `GatewayInitiateRequest` (`txnid`, `amount`, `split_plan`, `payment_mode`, `surl`, `furl`, `udf1..5`) | `GatewayInitiateResult` (`checkout_flow`, `checkout_url`, `access_key`, `split_payload_sent`) | Calls upstream `initiateLink` (or local mock), returns redirect URL / access key |
| `verify_callback_payload(payload, **runtime_overrides)` | Raw POST form/JSON dict + optional `raw_body`, `signature_header` | `GatewayCallbackResult` (`txnid`, `gateway_payment_id`, `amount`, `normalized_status`, `actual_payment_mode`) | Verifies cryptographic signature via `hmac.compare_digest` and normalizes status & actual payment instrument |
| `retrieve_transaction_status(txnid, amount, ...)` | `txnid`, expected `amount`, payer email/phone, runtime `retrieve_url` | `GatewayStatusResult` (`normalized_status`, `gateway_payment_id`, `amount`, `actual_payment_mode`) | Authoritative Server-to-Server (S2S) verification immune to spoofed browser redirects |

### Extending to a Second Gateway (Razorpay / Cashfree / Stripe)
Implement a new subclass of `PaymentGatewayAdapter`, register its enum in `GatewayProvider`, and map:
- **Splits:** `SplitPlan.legs` → Razorpay Route `transfers[]` (paise) or Cashfree Easy Split `order_splits[]` or Stripe `transfer_data`/`application_fee_amount`.
- **Signature Verification:** `hmac.compare_digest` over vendor raw body/signature (`X-Razorpay-Signature`, `x-webhook-signature`, `Stripe-Signature`).
- **Status Normalization:** Map vendor states strictly into `GatewayAttemptStatus` (`SUCCESS | PENDING | FAILED | USER_CANCELLED | EXPIRED`) so `apply_verified_gateway_outcome()` and `pt_sync.py` require **zero changes**.

---

## 2. Easebuzz Protocol Reference & Hidden Production Gotchas

### Endpoints by Environment
| Operation | Beta / Test (`easebuzz_env="test"`) | Production (`easebuzz_env="prod"`) |
| :--- | :--- | :--- |
| Initiate Link (`POST` form-urlencoded) | `https://testpay.easebuzz.in/payment/initiateLink` | `https://pay.easebuzz.in/payment/initiateLink` |
| Hosted Redirect Checkout | `https://testpay.easebuzz.in/pay/{access_key}` | `https://pay.easebuzz.in/pay/{access_key}` |
| Transaction Retrieve API v2.1 (`POST`) | `https://testdashboard.easebuzz.in/transaction/v2.1/retrieve` | `https://dashboard.easebuzz.in/transaction/v2.1/retrieve` |

### Pipe-Safe Sanitization & Exact SHA-512 Formulas
1. **Input Sanitization (`sanitize_easebuzz_field`):** Strip `|`, `\r`, `\n`, and ASCII control chars (`\x00-\x1f\x7f`) from `productinfo`, `firstname`, `email`, and `udf1..udf10` before computing hashes — otherwise a payer typing `|` into their name breaks or forges the pipe-delimited hash!
2. **Forward Initiate Hash:**
   ```text
   sha512(key|txnid|amount|productinfo|firstname|email|udf1|udf2|udf3|udf4|udf5|udf6|udf7|udf8|udf9|udf10|salt)
   ```
3. **Reverse Callback / Webhook Hash:**
   ```text
   sha512([additional_charges|]salt|status|udf10|udf9|udf8|udf7|udf6|udf5|udf4|udf3|udf2|udf1|email|firstname|productinfo|amount|txnid|key)
   ```
   - **Must-Have Production Fallback (`additional_charges="0.00"` quirk):** Live Easebuzz gateways frequently send `additional_charges="0.00"` (or `"0"`) in the POST body while computing the hash **without** prepending `"0.00|"`. Always verify with `additional_charges` first via `hmac.compare_digest`; if that fails and `additional_charges in {"0", "0.0", "0.00"}`, verify again with `additional_charges=""`.
   - Always check `len(received_hash) == 128` before comparison.
4. **Retrieve API v2.1 Hash:**
   ```text
   sha512(key|txnid|salt)
   ```
   Parse `body["msg"]` defensively — Easebuzz returns either a `list[dict]` (take `msg[0]`) or a single `dict` depending on version/status.

### Mode-Lock Arbitrage Defense (`show_payment_mode`)
- When `ENFORCE_PAYMENT_MODE_LOCK=True`, include `show_payment_mode` in `initiateLink`:
  `UPI -> "UPI"`, `DEBIT_CARD -> "DC"`, `CREDIT_CARD -> "CC"`, `NETBANKING -> "NB"`, `WALLET -> "MW"`.
- On callback/webhook/retrieve, normalize returned `mode` + `card_type` (`normalize_easebuzz_actual_mode`) back to `PaymentInstrumentMode`. If `actual_mode != attempt.payment_mode`, record `payment_mode_mismatch = True`, `needs_reconciliation = True`, and append an audit reconciliation note.

### Unique `txnid` Contract (`payment_engine/txnid.py`)
- Easebuzz requires globally unique `txnid` per attempt, max 40 safe chars (`^[A-Za-z0-9_-]{8,40}$`).
- Format: `{PREFIX}{YYMMDD}{base36(record_id)}A{base36(attempt_seq)}{secrets.token_hex(5).upper()}` (40 bits CSPRNG entropy per attempt; optional HMAC-SHA256 obscured mode).

---

## 3. Runtime Mock / Beta / Production Switcher & Strict Key Isolation (`0019`)

Teams frequently need to test **Mock → Easebuzz Beta (Sandbox) → Easebuzz Production** without redeploying Docker containers, while guaranteeing production can **never** accidentally fall back to Mock or Beta.

### Database Schema (`finance_settings` migration `0019`)
```sql
ALTER TABLE finance_settings
  ADD COLUMN use_mock_payment BOOLEAN NULL,
  ADD COLUMN payment_target_env VARCHAR(20) NULL,
  ADD CONSTRAINT ck_finance_settings_payment_target_env
    CHECK (payment_target_env IS NULL OR payment_target_env IN ('beta', 'production'));
```

### Environment Variables & Strict Key Isolation (`config.py`)
```env
APP_ENV=staging               # development | staging | test | production
PAYMENT_MODE=live             # mock | live
USE_MOCK_PAYMENT=             # optional bool default (overridable in Admin when APP_ENV != production)
PAYMENT_TYPE=beta             # optional beta | production default
EASEBUZZ_BETA_KEY=...
EASEBUZZ_BETA_SALT=...
EASEBUZZ_PROD_KEY=...
EASEBUZZ_PROD_SALT=...
EASEBUZZ_ENABLE_SPLITS=true
ENFORCE_PAYMENT_MODE_LOCK=true
```
- **Zero Cross-Env Key Bleed (`get_easebuzz_credentials(target_env)`):**
  - `"production"` uses `EASEBUZZ_PROD_KEY`/`SALT` (falls back to legacy `EASEBUZZ_KEY`/`SALT` **only** when `EASEBUZZ_ENV == "prod"`).
  - `"beta"` uses `EASEBUZZ_BETA_KEY`/`SALT` (falls back to legacy `EASEBUZZ_KEY`/`SALT` **only** when `EASEBUZZ_ENV == "test"`).
- **4 Mandatory Safety Rules:**
  1. `APP_ENV=production` **startup validator** refuses `PAYMENT_MODE != "live"`, `EASEBUZZ_ENV != "prod"`, missing/placeholder keys, or `COOKIE_SECURE=false`.
  2. `resolve_payment_runtime_from_settings()` **hard-overrides** `use_mock_payment = False` and `payment_target_env = "production"` whenever `settings.is_production` is `True`.
  3. `PUT /api/v1/admin/finance/settings` returns **`422`** if an admin attempts to enable Mock/Beta in `production` **or** attempts to turn Mock OFF when `has_easebuzz_credentials(next_target_env)` is `False`.
  4. On `localhost` / `development`, unset `payment_target_env` defaults to `"beta"` even if `.env` carries `EASEBUZZ_ENV=prod`.

---

## 4. Dedicated `surl` / `furl` Callbacks, S2S Webhooks & Public Status Polling

### Browser Redirect Callback Matrix (`routers/checkout.py`)
- `POST /api/v1/payments/callback/easebuzz/success` (dedicated `surl`)
- `POST /api/v1/payments/callback/easebuzz/failure` (dedicated `furl`)
- `POST /api/v1/payments/callback/easebuzz` (backward-compatible unified alias)
- `GET` handlers on all three paths (gracefully redirect page refreshes to `/register/payment-status?status=pending|failed&txnid=...`)

**Critical Security Flow (`_handle_easebuzz_browser_callback`):**
1. Parse `application/x-www-form-urlencoded` (default Easebuzz browser POST) or `application/json`.
2. **Never trust `route_hint` (`surl` vs `furl`)** — always run `verify_easebuzz_reverse_hash()` + exact paise match + (when `runtime.payment_mode == "live"` and status is `SUCCESS`) live S2S `retrieve_transaction_status()`.
3. **Cross-Site Cookie Survival:** Because Easebuzz POSTs cross-site, `SameSite=Strict` cookies are stripped. Return **`303 See Other`** (converts POST → GET):
   - Confirmed / Already Paid → `{public_base_url}/register/success/{uuid}?token={hmac_15m}` (or `/register/form-success/{uuid}?token=...`).
   - Pending / Cancelled / Expired / Failed / Hash Error → `{public_base_url}/register/payment-status?status={pending|cancelled|expired|failed|error}&txnid=...&slug=...&kind=...&reason=...`.
   - If `Accept: application/json` (API test / XHR), return `200 JSON` with `callback_route`.

### S2S Webhook Deduplication (`routers/webhooks.py`)
- Endpoint: `POST /api/v1/webhooks/easebuzz` (`120/min`, accepts form or JSON).
- Verifies SHA-512 reverse hash first (rejects forged payloads with `400` before touching `payment_webhook_events`).
- Computes deterministic `event_id = header_event_id or payload["event_id"] or f"eb:{txnid}:{raw_status.lower()}:{easepayid or payload_hash[:16]}"`.
- Inserts into `payment_webhook_events` via `ON CONFLICT (event_id) DO NOTHING RETURNING id`. If `None`, rolls back and returns `{"status": "duplicate_ignored", "processed": False}` immediately.
- Dispatches standalone multi-item PTs (`linked_registration_id IS NULL AND linked_form_registration_id IS NULL`) to `process_easebuzz_callback_or_webhook()`, and single/form orders to `process_single_easebuzz_callback_or_webhook()`.

### Public Status Endpoint (`GET /api/v1/payments/status/{txnid}?refresh=true`)
- Sets `Cache-Control: no-store, no-cache, must-revalidate`.
- Looks up across `Registration`, `FormRegistration`, and standalone `PaymentTransaction` (including `sub_orders` summary).
- When `refresh=true` in live mode and the order is still unpaid, calls Easebuzz `v2.1/retrieve` live, settles paid transactions atomically (allocating `receipt_no` + syncing PT), and returns a fresh signed `success_url` so `PaymentStatusPage.tsx` transitions directly to the official receipt.

---

## 5. Full-Fidelity Local Mock Gateway Parity (`gateways/mock.py` & `routers/payments.py`)

Never bypass crypto or split math in development/CI. `MockGatewayAdapter` runs the **exact same** `compute_easebuzz_initiate_hash`, `to_easebuzz_split_payments`, and `verify_easebuzz_reverse_hash` code paths using `MOCK_EASEBUZZ_KEY` + `MOCK_PAYMENT_SECRET`:

- `POST /api/v1/payments/mock-sign` — returns a SHA-512 reverse-signed success callback payload for a category or dynamic-form `txnid`.
- `POST /api/v1/payments/mock-fail` — marks registration + PT attempt `FAILED`/`CANCELLED` for retry testing.
- `POST /api/v1/payments/mock-pending` — marks registration `PROCESSING` + PT attempt `PENDING` to test `PaymentStatusPage` pending UX.
- `POST /api/v1/webhooks/easebuzz/simulate-mock` — signs a mock webhook (`success | failure | userCancelled`) and executes the real `process_single_easebuzz_callback_or_webhook` handler.
- **Hard Guard:** Every `/mock-*` and `/simulate-mock` endpoint calls `runtime = await resolve_payment_runtime(db)` and raises **`404 Not Found`** whenever `runtime.payment_mode != "mock"`.
