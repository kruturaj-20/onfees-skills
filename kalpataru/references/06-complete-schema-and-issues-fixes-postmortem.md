# Ref 06 — Complete 21-Table Schema (`0001..0020`), Route Map & 10 Production Postmortems

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Testing & DevOps Pack:** [devops-docker-nginx-and-testing-pack.md](../templates/devops-docker-nginx-and-testing-pack.md) • **Payments Master:** [../../payments/BLUEPRINT.md](../../payments/BLUEPRINT.md)

---

## 1. Complete 21-Table PostgreSQL Schema & Migration Ledger (`0001..0020`)

| Migration | Tables / Columns / Indexes Created |
| :--- | :--- |
| `0001` | Core `admins`, `categories`, `counters` (`receipt_no` initialized at `1200` → first receipt `#1201`), `registrations`, `audit_logs`. |
| `0002` | Hardening indexes, `payment_webhook_events` (`event_id` unique), `registration_payment_attempts`, `security_rate_events`, `api_idempotency_keys`, `draft_session_token_hash`, `needs_reconciliation`. |
| `0003` | Hybrid finance: `finance_settings` (singleton `id=1`, encrypted bank/UPI vault, `gateway_fee_bps`, `gateway_gst_bps`), `payment_method`, `payment_reference`, `gateway_fee_paise`, `net_amount_paise`, `settlement_status`, `settlement_reference`, `settled_at`. |
| `0004` | `player_photos` (`image_data` BYTEA, `sha256_hash`, `dhash_64`, `face_dhash_64`, `quality_metrics` JSONB) + `registrations.photo_id`. |
| `0005` | `registrations.consent_at`, `consent_version`, `consent_text_hash`, `policy_flags` JSONB. |
| `0006` | `categories.min_age`, `max_age`, `max_registrations`, `opens_at`, `closes_at`. |
| `0007` | Dynamic Form Studio: `form_templates`, `published_forms` (`schema_config` JSONB, `public_slug`, `entry_fee_paise`), `form_registrations` (`submitted_data` JSONB, `receipt_no`). |
| `0008` | Unified Payment Engine: `settlement_accounts` (Option 4-B singleton platform + default organizer indexes), `payment_fee_configs` (versioned JSONB + singleton active index), `payment_transactions`, `payment_transaction_items`, `payment_gateway_attempts`, plus `settlement_account_id` FK on `categories` & `published_forms`. |
| `0009` | Drop legacy Razorpay columns; standardize Easebuzz `txnid`, `easepayid`, `easebuzz_account_label`. |
| `0010` | `convenience_fee_paise`, `total_payable_paise`, `selected_payment_mode` on `registrations`, `form_registrations`, and `registration_payment_attempts`. |
| `0011` | Unique mobile per category / form baseline partial indexes (`WHERE payment_status = 'PAID'`). |
| `0012` | `registrations`: `wing`, `standard`, `father_name`, `father_mobile`, `mother_name`, `mother_mobile`, `wish_to_be_captain`, `tshirt_size`, `tshirt_name`. |
| `0013` | `registration_id_cards` (AES-256-GCM encrypted minor age-proof documents) + `registrations.id_card_id`. |
| `0014` | **Family-Safe Mobile Uniqueness:** Drop global mobile index on `registrations`; add `uq_registrations_paid_adult_mobile_category` (adults only), `uq_registrations_paid_mobile_name_category`, and `uq_registrations_paid_flat_name_category`. |
| `0015` | Per-category & per-form gapless `sequence_no` on `registrations` & `form_registrations` (`uq_registrations_category_sequence_no`, `uq_form_registrations_form_sequence_no`). |
| `0016` | Update default `payment_fee_configs` schedule (`UPI ₹5`, `NB ₹15`, `DC/CC 1.5%`, `18% GST`). |
| `0017` | Beta adult `min_age` & open-schedule defaults. |
| `0018` | `form_payment_attempts` ledger table (retry/mode-switch history for dynamic forms) + `PAYER` convenience-fee `net_amount_paise` backfill (`gateway_fee_paise = 0` when payer bears convenience fee). |
| `0019` | **Runtime Payment Mode Switcher:** Adds `use_mock_payment` (`Boolean`, nullable) and `payment_target_env` (`VARCHAR(20)`, `CHECK (NULL OR IN ('beta','production'))`) to `finance_settings`. |
| `0020` | **Relax Age Check Constraint:** Drops restrictive age bounds on `registrations` (`age > 0` only) so division eligibility stays policy-driven rather than hard DB-blocked; `5877e8e` restores `wish_to_be_captain` across registration forms, admin desk & PDF receipts. |

---

## 2. Complete API Surface Map

- **Health & Public Branding:** `GET /health`, `GET /api/v1/branding`, `GET /api/v1/assets/logo`, `GET /api/v1/categories`, `GET /api/v1/categories/{slug}`.
- **Public Single-Category Checkout & Recovery:** `POST /api/v1/phone/check`, `POST /api/v1/photos/upload`, `POST /api/v1/id-cards/upload`, `POST /api/v1/payments/create-order`, `POST /api/v1/payments/verify`, `GET /api/v1/payments/status/{txnid}?refresh=true`, `GET /api/v1/registrations/{uuid}`, `POST /api/v1/registrations/{uuid}/unlock-receipt`, `GET /api/v1/registrations/{uuid}/receipt.pdf`, `POST /api/v1/registrations/recover`.
- **Public Multi-Item Unified Checkout:** `GET /api/v1/checkout/catalog`, `POST /api/v1/checkout/quote`, `POST /api/v1/checkout/initiate`.
- **Public Dynamic Forms:** `GET /api/v1/public/forms`, `GET /api/v1/public/forms/{slug}`, `POST /api/v1/public/forms/{slug}/phone/check`, `POST /api/v1/public/forms/{slug}/create-order`, `POST /api/v1/public/forms/{slug}/verify-payment`, `GET /api/v1/public/forms/{slug}/registrations/{uuid}`, `GET /api/v1/public/forms/{slug}/registrations/{uuid}/receipt.pdf`, `POST /api/v1/public/forms/recover`.
- **Gateway Callbacks, Webhooks & Dev Mock Helpers:**
  - `POST` (+ `GET` fallback) `/api/v1/payments/callback/easebuzz/success`, `/api/v1/payments/callback/easebuzz/failure`, `/api/v1/payments/callback/easebuzz`.
  - `POST /api/v1/webhooks/easebuzz`.
  - Dev/mock only (`404` when live): `POST /api/v1/payments/mock-sign`, `/mock-fail`, `/mock-pending`, `POST /api/v1/public/forms/payments/mock-sign`, `POST /api/v1/webhooks/easebuzz/simulate-mock`.
- **Admin Console (`/api/v1/admin/*`, `HttpOnly` JWT + `X-CSRF-Token`):**
  - Auth & Dashboard: `/auth/login`, `/auth/logout`, `/auth/me`, `/dashboard`, `/audit-logs`.
  - Finance & Runtime Switcher: `GET/PUT /finance/settings` (bank vault + Mock/Beta/Prod toggle), `POST /finance/bank-reveal` (`5/min` step-up password), `POST /finance/settle-batch`.
  - Categories & Registrations: `PATCH /categories/{slug}`, `GET /categories/{slug}/qr-poster.pdf`, `GET /registrations`, `POST /registrations/direct`, `POST /registrations/{uuid}/record-payment`, `POST /registrations/{uuid}/settlement`, `GET /registrations/{uuid}/{photo|id-card|receipt.pdf}`, `POST /photos/{id}/override-eligibility`, `GET /exports/registrations.{csv|xlsx|pdf}`.
  - Dynamic Forms Admin: `GET /forms/templates`, `GET/POST /forms`, `PATCH/DELETE /forms/{id}`, `POST /forms/{id}/clone`, `GET /forms/{id}/qr-poster.pdf`, `GET /forms/{id}/registrations`, `GET /forms/{id}/exports.{csv|xlsx}`.
  - Payment Engine Admin (`/admin/payment-engine/*`): `GET/PUT /fee-config`, `GET/POST /settlement-accounts`, `PATCH /settlement-accounts/{id}`, `PATCH /categories/{slug}/settlement-account`, `PATCH /forms/{id}/settlement-account`, `GET /transactions`, `GET /transactions/{uuid}`, `POST /transactions/{uuid}/reconcile`.

---

## 3. Ten Real Production Postmortems (Issues & Permanent Fixes)

| # | Production Issue Encountered | Root Cause | Permanent Fix Pattern |
| :--- | :--- | :--- | :--- |
| **1** | **Convenience-Fee Mode Arbitrage** | Payer selected cheap UPI (`₹5.90` fee) at `/create-order`, then paid via Credit Card (`1.5%` MDR) inside the Easebuzz UI. | Send `show_payment_mode` (`UPI\|DC\|CC\|NB\|MW`) on `initiateLink`; compare returned `mode`/`card_type` against `requested_payment_mode` and stamp `payment_mode_mismatch = True` + `needs_reconciliation = True`. |
| **2** | **Cross-Site Callback Cookie Drop (`SameSite=Strict`) & Failed Receipt Access** | Easebuzz browser POST to `surl` is cross-site, so `SameSite=Strict` cookies are omitted and raw JSON renders in the browser tab. | Verify callbacks statelessly via SHA-512 + S2S `v2.1/retrieve`, mint a 15m HMAC receipt token, and return `303 See Other` to `/register/success/{uuid}?token=...` (or `/register/payment-status?status=...`). |
| **3** | **Easebuzz Rejects `split_payments` on Zero-Fee Orders** | Sending `{"organizer": 1000.0, "platform": 0.0}` causes Easebuzz `initiateLink` to reject the `0.0` split leg. | Omit every `leg.amount <= Decimal("0.00")` in `SplitPlan.to_easebuzz_split_payments()` and assert `sum(legs) == total_payable` down to `Decimal("0.00")`. |
| **4** | **Webhook vs Browser `/verify` Double-Receipt Race** | Concurrent S2S webhook + browser `/verify` read `payment_status='PENDING'` simultaneously and allocated two `receipt_no`s. | Acquire `SELECT ... FOR UPDATE` on registration/PT + `counters` row inside a single DB transaction; deduplicate webhooks via `payment_webhook_events(event_id)` `ON CONFLICT DO NOTHING`. |
| **5** | **Cross-Category `photo_id` Swap & Kids Sibling Phone Block** | Reusing a verified Adult `photo_id` on a Kids category bypassed FairFace; global `(category_id, mobile)` unique index blocked parents registering two children on one phone. | Re-run `evaluate_photo_category_fit()` inside `/create-order` against the target category; scope mobile uniqueness to adults (`0014`) while keying kids on `(category_id, mobile, normalized_name_key)` + cross-parent SIM check. |
| **6** | **Localhost QR Posters Printed for Notice Boards** | Admins downloaded A4 QR posters from dev/staging with `PUBLIC_BASE_URL=http://localhost:5173`. | Detect `is_localhost_public_url` on `pdf_poster.py` and paint an unmistakable warning banner across the poster. |
| **7** | **Beta vs Production Easebuzz Key Bleed** | Single `EASEBUZZ_KEY`/`SALT` env vars caused dev/beta switches to sign against the wrong gateway host or fail hash checks. | Isolate `EASEBUZZ_BETA_KEY`/`SALT` from `EASEBUZZ_PROD_KEY`/`SALT` via `get_easebuzz_credentials(target_env)` with env-gated fallback; hard-lock `APP_ENV=production` against Mock/Beta (`422` on toggle). |
| **8** | **Easebuzz `additional_charges="0.00"` Reverse-Hash Failure** | Live Easebuzz callbacks sent `additional_charges="0.00"` in POST form fields while signing the reverse SHA-512 **without** prepending `"0.00|"`. | In `verify_easebuzz_reverse_hash()`, check with `additional_charges` first, then retry with `additional_charges=""` whenever `additional_charges in {"0", "0.0", "0.00"}`. |
| **9** | **SURL Route Spoofing & Stuck Pending Redirects** | Trusting `/callback/easebuzz/success` alone or dumping non-success returns back to `/` caused false confirmations or users double-paying stuck UPI orders. | Route both `surl` and `furl` through one shared cryptographic + `v2.1/retrieve` handler; redirect all non-confirmed states to `/register/payment-status` (`PaymentStatusPage.tsx`) with live "Check Payment Status Now" re-verification. |
| **10** | **Convenience Fee & GST Leaked onto Official Association Receipts (`eef1994`)** | Printing `total_payable_paise` on official society receipts overstated association collections by the platform convenience fee + GST. | Official PDF receipts (`pdf_receipt.py`, `pdf_form_receipt.py`) display **only** `fee_paise` (entry fee); convenience fee + GST remain itemized on checkout breakdowns, PT ledger, and split settlement reports. |

---

## 4. Verification Checklist Before Go-Live

1. **Unit & Config Guards:** `pytest tests/test_payment_engine.py` passes all Decimal fee/GST/slab/bearer, Option 4-B split, `txnid`, `additional_charges="0.00"` hash, runtime Mock/Beta/Prod isolation, PT sub-order sync, and SURL/FURL status tests.
2. **Concurrency & Idempotency:** Simultaneous `/verify` + `/webhooks/easebuzz` produces exactly 1 `receipt_no`; superseded delayed capture stamps `DUPLICATE_PAID_NEEDS_REFUND`; late `failure` webhook never downgrades `PAID`.
3. **Photo KYC & Security:** `test_photo_validation.py`, `test_edge_cases_and_security.py`, `test_hybrid_finance_and_vault.py`, `test_config_and_pdf.py` (`entry fee only` assertion), and `onfees-audit.py --track kalpataru` → `0 FAIL`.
4. **Browser E2E:** Playwright suite (`kpl`, `dynamic-forms`, `payment-engine`, `child-id-card`, `photo-authenticity`) passes against built Nginx container.
