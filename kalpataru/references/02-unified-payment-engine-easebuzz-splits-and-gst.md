# Ref 02 — Unified Payment Engine: Convenience Fees (`18%` GST), Option 4-B Splits, Runtime Switcher, `pt_sync`, Dedicated `surl`/`furl` & Live Reconciliation

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Drop-In Starter Code:** [easebuzz-split-and-fee-engine-pack.md](../templates/easebuzz-split-and-fee-engine-pack.md) • **Deep Cross-Track Master:** [../../payments/BLUEPRINT.md](../../payments/BLUEPRINT.md)

---

## 1. End-to-End Payment Architecture (Live Kalpataru `0020` Parity)

Kalpataru's isolated `backend/app/payment_engine/` + `backend/app/services/payments.py` architecture powers **three** checkout flows through **one** unified transaction ledger (`payment_transactions`, `payment_transaction_items`, `payment_gateway_attempts`):

| Checkout Flow | Public Entry Endpoints | Order Table | Unified PT Sync (`pt_sync.py`) |
| :--- | :--- | :--- | :--- |
| **1. Single Category Registration** | `POST /api/v1/payments/create-order`, `/verify` | `registrations` + `registration_payment_attempts` | Synced via `upsert_pt_and_sub_order_for_single_order(item_kind="KPL_CATEGORY")` |
| **2. Dynamic Event Form Registration** | `POST /api/v1/public/forms/{slug}/create-order`, `/verify-payment` | `form_registrations` + `form_payment_attempts` | Synced via `upsert_pt_and_sub_order_for_single_order(item_kind="PUBLISHED_FORM")` |
| **3. Multi-Item Unified Cart Checkout** | `GET /api/v1/checkout/catalog`, `POST /checkout/quote`, `POST /checkout/initiate` | Native `payment_transactions` + `payment_transaction_items` + `payment_gateway_attempts` | Native multi-item PT (`linked_*_id = NULL`) |

All three flows share:
- **Zero-float exact money** (`integer paise` in DB, `Decimal` `ROUND_HALF_UP` in Python, `parseDecimalHundredths` in React).
- **Runtime Mock / Beta / Production routing** (`finance_settings` migration `0019` + `ResolvedPaymentRuntime`).
- **Strict Beta vs Production Easebuzz key/salt isolation** (`EASEBUZZ_BETA_*` vs `EASEBUZZ_PROD_*`).
- **Dedicated `surl`/`furl` browser callbacks + S2S `/webhooks/easebuzz` + `GET /api/v1/payments/status/{txnid}?refresh=true`**.
- **Official PDF receipt separation (`eef1994`):** Official PDF receipts display **only** `fee_paise` (entry fee) — never convenience fee or GST.

---

## 2. Configurable Convenience-Fee + `18%` GST Engine (`payment_engine/fee_engine.py`)

Rules are versioned in PostgreSQL (`payment_fee_configs`, singleton partial unique index `WHERE is_active = true`) and validated via strict Pydantic (`extra="forbid"`, `to_decimal()` explicitly rejecting `float` and `bool`):

| Rule Type | Supported Fields | Default Live Schedule (`DEFAULT_FEE_CONFIG_DICT`) |
| :--- | :--- | :--- |
| `FLAT` | `flat_amount`, `min_fee`, `max_fee` | `UPI`: **`₹5.00` + `18%` GST** (`₹5.90` total); `NETBANKING`: **`₹15.00` + `18%` GST** (`₹17.70` total) |
| `PERCENTAGE` | `percent` (`0..25%`), `min_fee`, `max_fee` | `DEBIT_CARD`: **`1.50%` + `18%` GST**; `CREDIT_CARD`: **`1.50%` + `18%` GST**; `DEFAULT`: **`1.50%` + `18%` GST** |
| `SLAB` | Strictly increasing `up_to` tiers ending with `up_to: null` catch-all | Custom admin schedules via `PUT /api/v1/admin/payment-engine/fee-config` (`version + 1`) |

- **Selectable Modes (`SELECTABLE_PAYMENT_MODES`):** `("UPI", "NETBANKING", "DEBIT_CARD", "CREDIT_CARD")`. `WALLET` remains valid in enum/legacy data but is excluded from public UI previews.
- **Helper (`compute_convenience_fee_paise_for_mode`):** Returns `(0, 0, "FREE", "Free Registration (₹0)")` when `base_fee_paise <= 0`, otherwise runs exact `calculate_fee_breakdown()`.
- **Fee Bearer Policy (`FeeBearer`):**
  - `PAYER` *(default)*: Payer pays `base + convenience_fee + gst_on_fee`; organizer receives `100%` of `base` (`gateway_fee_paise = 0`, `net_amount_paise = fee_paise`).
  - `MERCHANT`: Payer pays `base`; `estimated_merchant_fee` is recorded for treasury net accounting.
- **Mid-Checkout Price / Fee-Config Drift Guard:**
  - `POST /api/v1/checkout/initiate` validates `expected_fee_config_hash` and `expected_total_payable_paise`. If an admin changed a fee or rule mid-session, the server returns **`409 Conflict`** with `X-Updated-Total-Paise` and `X-Updated-Fee-Config-Hash` headers so the UI refreshes cleanly without double-charging.
  - `POST /api/v1/payments/create-order` similarly guards `expected_fee_paise` (`409` with `X-Updated-Fee-Paise`).

---

## 3. Option 4-B Multi-Party Split Engine (`payment_engine/split_engine.py`)

`settlement_accounts` separates two strictly enforced roles:
1. **`ORGANIZER` (Flexible per-event routing):** Default society account (`uq_settlement_accounts_default_organizer`) plus optional additional organizer accounts assignable per `Category` (`PATCH /admin/payment-engine/categories/{slug}/settlement-account`) or `PublishedForm` (`PATCH /admin/payment-engine/forms/{form_id}/settlement-account`).
2. **`PLATFORM_CONVENIENCE` (Fixed global singleton):** Enforced by `uq_settlement_accounts_singleton_platform`. Receives `convenience_fee + gst_on_fee`. Individual events/categories are **hard-blocked (`400`)** from routing base fees to `PLATFORM_CONVENIENCE`.

### Hard Pre-Initiation Split Invariants (`validate_and_build_splits`)
1. Every item line total must be `> ₹0.00`; multiple items targeting the same organizer account are aggregated into one split leg preserving first-seen order.
2. **Zero-Leg Omission:** If `convenience_charge == ₹0.00` (e.g. Zero-UPI or `MERCHANT` bearer), the platform leg is **omitted** from Easebuzz `split_payments` so Easebuzz never rejects `0.0` split values.
3. **Exact-Paisa Sum Check:** `sum(leg.amount) == total_payable` down to `Decimal("0.00")` before any HTTP call to Easebuzz.
4. **Strict Label Validation:** In live Easebuzz mode (`strict_gateway_labels=True`), missing or duplicate `easebuzz_account_label` values raise `SplitValidationError` before initiation.
5. **Percentage Split Helper (`allocate_percentage_splits`):** Validates percentages sum to `100.00%` and assigns any `₹0.01` rounding residual deterministically to the primary share.

---

## 4. Runtime Mock / Beta / Production Switcher & Strict Key Isolation (`0019`)

Migration `20260118_0019_finance_payment_runtime_mode.py` adds two nullable runtime override columns to `finance_settings`:
- `use_mock_payment: bool | None` (`True` = built-in Mock checkout panel; `False` = live Easebuzz redirect; `None` = inherit `.env`).
- `payment_target_env: Literal["beta", "production"] | None` (`ck_finance_settings_payment_target_env`: `'beta'` → `testpay.easebuzz.in`, `'production'` → `pay.easebuzz.in`).

### Deterministic Runtime Resolution (`resolve_payment_runtime`)
1. **`APP_ENV=production` Hard Lock:** Forces `use_mock_payment = False` and `payment_target_env = "production"`. `settings.mock_toggle_allowed` is `False`, and `PUT /api/v1/admin/finance/settings` returns **`422`** if anyone tries to enable Mock or Beta in production.
2. **Localhost / Dev Safety Default:** When `payment_target_env` is unset and `is_localhost_public_url` or `app_env == "development"`, target defaults to `"beta"` even if `.env` sets `EASEBUZZ_ENV=prod`.
3. **Credential Pre-Check on Switch:** Turning Mock `OFF` in `PUT /api/v1/admin/finance/settings` returns **`422`** unless `settings.has_easebuzz_credentials(next_target_env)` is `True` (non-empty and free of `CHANGE_ME`/`REPLACE_ME`).
4. **Strict Beta vs Production Key Isolation (`Settings.get_easebuzz_credentials`):**
   - `"production"` reads `EASEBUZZ_PROD_KEY`/`EASEBUZZ_PROD_SALT` (falling back to legacy `EASEBUZZ_KEY`/`SALT` **only** when `EASEBUZZ_ENV == "prod"`).
   - `"beta"` reads `EASEBUZZ_BETA_KEY`/`EASEBUZZ_BETA_SALT` (falling back to legacy `EASEBUZZ_KEY`/`SALT` **only** when `EASEBUZZ_ENV == "test"`).
   - Legacy test keys can **never** silently bleed into Production, and prod keys can never bleed into Beta.

---

## 5. Easebuzz Protocol, Pipe-Safe SHA-512, `show_payment_mode` Lock & Hosted Redirect

### Unique `txnid` Generator (`payment_engine/txnid.py`)
- Pattern: `{PREFIX}{YYMMDD}{base36(record_id)}A{base36(attempt_seq)}{token_hex(5).upper()}` (or optional HMAC-SHA256 obscured variant), validated by `^[A-Za-z0-9_-]{8,40}$`.
- **Every retry or mode switch mints a brand-new `txnid`** — old attempts are never overwritten or deleted.

### SHA-512 Formulas & `additional_charges="0.00"` Quirk (`gateways/easebuzz.py`)
1. **Sanitization:** `sanitize_easebuzz_field()` strips `|`, `\r`, `\n`, and ASCII control chars from every hashed field before signing.
2. **Forward Initiate Hash:** `sha512(key|txnid|amount|productinfo|firstname|email|udf1|...|udf10|salt)`.
3. **Reverse Response / Webhook Hash (`verify_easebuzz_reverse_hash`):**
   - Primary check (`hmac.compare_digest`): `sha512([additional_charges|]salt|status|udf10|...|udf1|email|firstname|productinfo|amount|txnid|key)`.
   - **Critical Easebuzz Quirk Fallback:** When Easebuzz sends `additional_charges` in `{"0", "0.0", "0.00"}`, it often signs the hash **without** prepending `additional_charges`. `verify_easebuzz_reverse_hash` checks with `additional_charges` first, then retries with `additional_charges=""` if it was zero!
4. **S2S Retrieve API v2.1 Hash:** `sha512(key|txnid|salt)` posted to `https://[test]dashboard.easebuzz.in/transaction/v2.1/retrieve`.
5. **Mode Arbitrage Lock (`show_payment_mode`):** Sends `UPI | DC | CC | NB | MW` on initiation when `ENFORCE_PAYMENT_MODE_LOCK=True`, then compares returned `mode` / `card_type` against `requested_payment_mode` and sets `payment_mode_mismatch = True` + `needs_reconciliation = True` on any discrepancy.
6. **Hosted Redirect (`frontend/src/lib/easebuzz.ts`):** `redirectToEasebuzzCheckout()` enforces a strict prefix allowlist (`https://pay.easebuzz.in/pay/` and `https://testpay.easebuzz.in/pay/`) before calling `window.location.assign(url)`, preventing open-redirect injection.

---

## 6. Unified PT + Sub-Order Sync (`payment_engine/pt_sync.py`)

Single KPL category orders and Dynamic Form orders mirror every lifecycle event into the unified `payment_engine` tables inside the same DB transaction:

1. **`upsert_pt_and_sub_order_for_single_order()`:**
   - Finds an existing `PaymentTransaction` linked via `PaymentTransactionItem.linked_registration_id` or `linked_form_registration_id` (or creates a new PT + single `PaymentTransactionItem` sub-order).
   - Marks all prior non-terminal `PaymentGatewayAttempt` rows (`CREATED | INITIATED | PENDING`) as **`SUPERSEDED`** (never deletes them) and appends a fresh `PaymentGatewayAttempt` (`attempt_seq = max + 1`).
   - Snapshots frozen `base_amount_paise`, `convenience_fee_paise`, `gst_on_fee_paise`, `total_payable_paise`, `fee_config_version`, `fee_config_hash`, and `split_breakdown_json`.
2. **`sync_pt_on_single_order_confirmed()`:**
   - **Monotonic Guard:** If PT is already `SUCCESS` with a *different* `gateway_payment_id` or `active_txnid`, stamps the late attempt **`DUPLICATE_PAID_NEEDS_REFUND`**, sets `tx.needs_reconciliation = True`, appends an audit reconciliation note, and never downgrades or overwrites the original receipt.
   - Otherwise updates winning attempt → `SUCCESS`, copies winning attempt's frozen numbers & `receipt_no` onto PT, and checks `actual_payment_mode != attempt.payment_mode` for arbitrage flagging.
3. **`sync_pt_on_single_order_status()`:**
   - Applies `PENDING | FAILED | USER_CANCELLED | EXPIRED` updates to the attempt and — **only if PT is not already `SUCCESS` and `tx.active_txnid == attempt.txnid`** — updates PT status. Late failure webhooks on superseded attempts can never clobber a newer attempt or a confirmed payment.

---

## 7. Dedicated `surl`/`furl` Callbacks, Status Polling, Webhooks & `PaymentStatusPage`

| Endpoint | Method | Role & Security Contract |
| :--- | :--- | :--- |
| `/api/v1/payments/callback/easebuzz/success` | `POST` (+ `GET` fallback) | Dedicated Easebuzz `surl`. **Never trusts the `/success` URL** — verifies SHA-512 reverse hash + exact paise + live S2S `v2.1/retrieve`, then `303 See Other` redirects to `/register/success/{uuid}?token=...` (or `/register/payment-status?status=...`). |
| `/api/v1/payments/callback/easebuzz/failure` | `POST` (+ `GET` fallback) | Dedicated Easebuzz `furl`. Verifies reverse hash, syncs `FAILED | USER_CANCELLED | EXPIRED | PENDING`, and `303` redirects to `/register/payment-status?status=...&txnid=...&slug=...&reason=...`. |
| `/api/v1/payments/callback/easebuzz` | `POST` (+ `GET` fallback) | Unified backward-compatible alias sharing `_handle_easebuzz_browser_callback()`. |
| `/api/v1/webhooks/easebuzz` | `POST` | S2S webhook (`120/min`). Deduplicates via `payment_webhook_events` (`ON CONFLICT DO NOTHING` on `event_id`), routes standalone multi-item PTs to `process_easebuzz_callback_or_webhook` and linked single/form orders to `process_single_easebuzz_callback_or_webhook`. |
| `/api/v1/payments/status/{txnid}?refresh=true` | `GET` | Public `no-store` status lookup across Category, Dynamic Form, and Multi-Item PTs. When `refresh=true` in live mode on an unpaid record, calls Easebuzz `v2.1/retrieve`, confirms paid orders atomically, and returns a signed `success_url` or `retry_url`. |
| `/api/v1/payments/mock-sign`, `/mock-fail`, `/mock-pending`, `/webhooks/easebuzz/simulate-mock` | `POST` | Strict dev/test helpers — return **`404`** whenever `resolve_payment_runtime(db).payment_mode != "mock"`. |

### `PaymentStatusPage.tsx` (`/register/payment-status`)
- Renders 6 explicit states: `SUCCESS`, `PENDING`, `USER_CANCELLED`, `EXPIRED`, `FAILED`, `ERROR` with Transaction ID, PT short ref, Payment Mode, Total Payable, and Sub-Order item list.
- On `PENDING`, warns the user **not to pay twice** and exposes **"Check Payment Status Now"** (`GET /api/v1/payments/status/{txnid}?refresh=true`), auto-navigating to the official receipt if Easebuzz confirms settlement.
- On `FAILED | USER_CANCELLED | EXPIRED`, provides a clean **"Retry Payment"** button back to `/register/{slug}?payment=failed` (reusing saved draft details with a fresh `txnid`) plus **"Recover Receipt"** (`/recover`).

---

## 8. Concurrency, Idempotency, Gapless Receipts & Admin Treasury Ops

1. **Deadlock-Free Order & Confirmation Locking:**
   - Order creation acquires sorted `pg_advisory_xact_lock(hashtext(...))` across `(mobile+category, mobile+name+category, flat+name+category)` plus `kpl_cat_cap:{category_id}` for capacity caps.
   - Confirmation locks `Registration`/`FormRegistration` + attempt + `counters` row with `SELECT ... FOR UPDATE`, allocating gapless global `receipt_no` (`1201+`) and per-category/per-form `sequence_no` (`1..N`) atomically.
2. **Idempotency & Anti-Hijack:**
   - `api_idempotency_keys` (`endpoint, idempotency_key, payload_hash`, `15m` TTL) replays exact retries (`200`) and rejects mutated retries (`409`).
   - `draft_session_token_hash` (`HttpOnly` cookie) blocks another browser from hijacking a `<30m` unpaid draft (`409`).
   - `expire_stale_pending_registrations()` marks unpaid `PENDING`/`PROCESSING` records older than `PENDING_ORDER_TTL_MINUTES` (`30m`) as `FAILED`/`CANCELLED`.
3. **Admin Payment Ops (`AdminPaymentsPage` & `AdminPaymentEnginePage`):**
   - **Live Gateway Switcher:** Toggle Mock ON/OFF and select Beta vs Production with key-readiness badges and instant `APP_ENV=production` lock indicator.
   - **AES-256-GCM Bank Vault:** Masked at rest (`••••1234`, `ka••••@icici`), step-up password reveal (`POST /api/v1/admin/finance/bank-reveal`, `5/min`), audit-logged, and **auto-cleared after 30 seconds** (and on component unmount).
   - **Offline Walk-In & Batch Settlement:** `POST /admin/registrations/direct` and `POST /admin/registrations/{uuid}/record-payment` confirm `DIRECT_BANK | DIRECT_UPI | CASH | CHEQUE` with `0` convenience fee and immediate gapless receipt; `POST /admin/finance/settle-batch` reconciles unsettled payments (`EASEBUZZ | CASH | CHEQUE | ALL_UNSETTLED`) under `FOR UPDATE` with a UTR/deposit reference.
   - **Unified PT Inspector & Reconciler:** Filter PTs by status/gateway/`needs_reconciliation`, inspect split legs & append-only attempt ledger, trigger one-click live Easebuzz `v2.1/retrieve` (`POST /admin/payment-engine/transactions/{uuid}/reconcile`), and manage Option 4-B organizer accounts.
4. **Official PDF Receipt Invariant (`eef1994`):** Both `pdf_receipt.py` and `pdf_form_receipt.py` print **only** `fee_paise` (never convenience fee + GST) as the receipted association entry amount.
