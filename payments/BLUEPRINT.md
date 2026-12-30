# OnFees Payments Master Blueprint — End-to-End Payment Gateway, Split Settlement, Status Recovery & Double-Entry Ledger Kit

> **Parent Skill:** [../SKILL.md](../SKILL.md) • **Composed From:** Live Kalpataru `payment_engine/` (`0001..0020`, Easebuzz Splits + `18%` GST + Runtime Switcher + `pt_sync` + `PaymentStatusPage` + Vault) **+** PhD ERP Finance (`fees_transactions` Double-Entry Ledger + Waterfall + Installments + UGC Refunds + GL/Tally XML + Bank Maker-Checker)

Use this **standalone or composable Track C** whenever you are designing, building, extending, or auditing **any** money-moving system: public checkout portals, multi-vendor marketplaces, university/school fee ERPs, club/event registration apps, clinic billing, or SaaS fee collection.

---

## 1. Choose Your Payment Architecture Mode

Pick the exact tier matching your application before creating tables:

| Mode | When to Use | Monetary Storage | Core Engines Activated |
| :--- | :--- | :--- | :--- |
| **`checkout-splits`** *(Kalpataru Pattern)* | Public event/registration portals, ticketed apps, club/society collections, multi-organizer marketplaces | `Integer` / `BigInteger` **paise** (`100` = `₹1.00`) + `Decimal("0.01")` `ROUND_HALF_UP` | Fee & `18%` GST Engine, Option 4-B Splits, Runtime Mock/Beta/Prod Switcher, Key Isolation, `pt_sync`, SURL/FURL + `PaymentStatusPage`, Bank Vault, Offline Desk & Batch Settlement |
| **`erp-ledger`** *(PhD Pattern)* | Multi-tenant universities, schools, hospitals, recurring billing ERPs requiring GL & Tally accounting | `Numeric(12, 2)` + append-only `prevent_fees_ledger_mutation` PG trigger | Immutable Double-Entry Ledger (`fees_transactions`), 5-Key Waterfall, Versioned Structures, 2–12 Installments, Dual Late Fees, Maker-Checker Waivers & UGC Refunds, 14-COA GL + Tally XML, Bank Maker-Checker |
| **`unified-hybrid`** *(Both Combined)* | Full ERP that collects online fees via Easebuzz/Razorpay splits **and** posts settled money into an immutable GL ledger | `paise` inside `payment_engine/` ↔ `Numeric(12, 2)` inside `fees_transactions` at capture boundary | **All 18 subsystems below** connected by deterministic `source_event_key = f"eb:{txnid}:{easepayid}"` idempotent bridge ([Ref 04 §5](./references/04-enterprise-double-entry-ledger-gl-refunds-and-maker-checker.md)) |

---

## 2. Complete 18-Subsystem Payment Capability Map

| # | Payment Subsystem | Production Responsibility | Deep Reference |
| :--- | :--- | :--- | :--- |
| **1** | **Zero-Float Exact Money Foundation** | Integer paise & `Decimal` `ROUND_HALF_UP`; runtime ban on `float`/`bool`; zero-float JS `parseDecimalHundredths` | [Ref 01](./references/01-pricing-gst-and-split-settlement-engine.md) |
| **2** | **Versioned Convenience-Fee & `18%` GST Engine** | DB-stored `PaymentFeeConfig` (`FLAT`, `PERCENTAGE`, `SLAB` with min/max caps), `PAYER` vs `MERCHANT` bearer, `409` mid-checkout drift headers | [Ref 01](./references/01-pricing-gst-and-split-settlement-engine.md) |
| **3** | **Option 4-B Multi-Party Split Engine** | Flexible per-event `ORGANIZER` accounts + singleton fixed `PLATFORM_CONVENIENCE` account, ₹0-leg omission, exact-paisa check, percentage residual reconciliation | [Ref 01](./references/01-pricing-gst-and-split-settlement-engine.md) |
| **4** | **Pluggable Gateway Adapter & Easebuzz Crypto** | `PaymentGatewayAdapter` ABC, pipe-safe `sanitize_easebuzz_field`, SHA-512 forward/reverse/v2.1 retrieve, `additional_charges="0.00"` fallback, `show_payment_mode` arbitrage lock | [Ref 02](./references/02-gateway-protocol-runtime-switching-and-callbacks.md) |
| **5** | **Runtime Mock / Beta / Production Switcher & Key Isolation** | Admin live toggle (`finance_settings` `0019`), isolated `EASEBUZZ_BETA_*` vs `EASEBUZZ_PROD_*` keys, localhost auto-beta, `APP_ENV=production` hard lock (`422`) | [Ref 02](./references/02-gateway-protocol-runtime-switching-and-callbacks.md) |
| **6** | **Dedicated `surl`/`furl` Callbacks, Webhooks & Status API** | Route-agnostic cryptographic + S2S `v2.1/retrieve` verification, `303 See Other` surviving `SameSite=Strict`, `GET` fallback, `payment_webhook_events` dedupe, `GET /payments/status/{txnid}?refresh=true` | [Ref 02](./references/02-gateway-protocol-runtime-switching-and-callbacks.md) |
| **7** | **Full-Fidelity Local Mock Gateway Parity** | `MockGatewayAdapter`, `build_signed_mock_easebuzz_callback`, `/mock-sign`, `/mock-fail`, `/mock-pending`, `/webhooks/easebuzz/simulate-mock` (`404` when live) | [Ref 02](./references/02-gateway-protocol-runtime-switching-and-callbacks.md) |
| **8** | **Unified PT + Sub-Orders + Attempt Sync (`pt_sync.py`)** | Mirrors single-item & dynamic-form orders into `PaymentTransaction` + `PaymentTransactionItem` + append-only `PaymentGatewayAttempt` (`SUPERSEDED`, `DUPLICATE_PAID_NEEDS_REFUND`) | [Ref 03](./references/03-pt-suborders-concurrency-and-reconciliation.md) |
| **9** | **Concurrency, Idempotency & Anti-Hijack Locks** | `ApiIdempotencyKey` payload-hash guard, `draft_session_token_hash`, sorted `pg_advisory_xact_lock`, `SELECT ... FOR UPDATE`, 30m stale TTL sweeper | [Ref 03](./references/03-pt-suborders-concurrency-and-reconciliation.md) |
| **10** | **Gapless Sequential Receipts & Entry-Fee Separation** | Row-locked `counters` (`1201+` or `RCP/{INST}/{SESSION}/{seq:06d}`), official receipts displaying `fee_paise` only (`eef1994`), 15m HMAC PDF tokens & `/recover` | [Ref 03](./references/03-pt-suborders-concurrency-and-reconciliation.md) |
| **11** | **Encrypted Treasury Vault, Walk-In Desk & Batch Settlement** | `HKDF-SHA256` + `AES-256-GCM` bank/UPI vault, `5/min` Argon2id step-up reveal (30s auto-hide), `DIRECT_BANK`/`DIRECT_UPI`/`CASH`/`CHEQUE` walk-in desk, `POST /finance/settle-batch`, one-click live S2S reconcile | [Ref 03](./references/03-pt-suborders-concurrency-and-reconciliation.md) |
| **12** | **Append-Only Double-Entry Fee Ledger (`fees_transactions`)** | Immutable ledger protected by PostgreSQL trigger (`UPDATE`/`DELETE` blocked), `source_event_key` unique dedupe, balance derived purely from `SUM(INCREASE) - SUM(DECREASE)` | [Ref 04](./references/04-enterprise-double-entry-ledger-gl-refunds-and-maker-checker.md) |
| **13** | **Deterministic 5-Key Allocation Waterfall & Versioning** | Strict `(selected, overdue, due_date, priority, id)` allocation, `unallocated_exception_amount`, draft-only edits, retroactive unpaid due sync | [Ref 04](./references/04-enterprise-double-entry-ledger-gl-refunds-and-maker-checker.md) |
| **14** | **Installments (`2..12`), Dual Late Fees & Waivers** | Fixed installment splitter (stage gate on Installment #1 only), overdue late-fee engine + milestone fines, maker-checker & batch waivers | [Ref 04](./references/04-enterprise-double-entry-ledger-gl-refunds-and-maker-checker.md) |
| **15** | **Maker-Checker Controls, UGC 5-Slab Refunds & Deposit Isolation** | Self-approval blocked at DB `CHECK` level, 5-slab refund calculator, 100% refundable `DEPOSIT` heads, safe `reverse_payment` + receipt voiding | [Ref 04](./references/04-enterprise-double-entry-ledger-gl-refunds-and-maker-checker.md) |
| **16** | **14-Account GL, Period Locks, 6-Format Tally XML & Bank Maker-Checker** | Mandatory GL mapping on active heads, `CLOSED_LOCKED` period guard, `json|csv|xlsx|pdf|sql|tally_xml` exports, dual-layer `MAKER`/`CHECKER` bank accounts + 5-tier cascade | [Ref 04](./references/04-enterprise-double-entry-ledger-gl-refunds-and-maker-checker.md) |
| **17** | **Frontend Checkout, `PaymentStatusPage`, Mock Panel & Admin Ops** | `PaymentModeSelector`, host-allowlisted `redirectToEasebuzzCheckout`, 6-state `PaymentStatusPage`, `MockCheckoutPanel` (QR/UPI/Card 3DS/NB), `AdminPaymentsPage` & `AdminPaymentEnginePage` | [Ref 05](./references/05-frontend-checkout-status-admin-ops-and-testing.md) |
| **18** | **Money-Path Pytest Matrix & 12 Payment Postmortems** | Unit, concurrency race, key-isolation, SURL/FURL spoofing, duplicate-capture & Playwright E2E test gates | [Ref 05](./references/05-frontend-checkout-status-admin-ops-and-testing.md) |

---

## 3. Canonical Payment State Machines & Monotonic Invariants

```mermaid
stateDiagram-v2
    [*] --> QUOTED
    QUOTED --> INITIATED: gateway initiateLink OK
    INITIATED --> PENDING: bank / UPI processing
    INITIATED --> SUCCESS: verified hash + S2S retrieve + receipt_no
    PENDING --> SUCCESS: webhook / status?refresh=true / admin reconcile
    INITIATED --> FAILED: bank decline / hash mismatch
    INITIATED --> USER_CANCELLED: payer closed gateway
    INITIATED --> EXPIRED: TTL > 30m or gateway timeout
    PENDING --> FAILED: S2S retrieve failed
    FAILED --> INITIATED: retry mints NEW txnid (old attempt -> SUPERSEDED)
    USER_CANCELLED --> INITIATED: retry mints NEW txnid
    EXPIRED --> INITIATED: retry mints NEW txnid
    SUCCESS --> SUCCESS: idempotent replay (same easepayid)
    SUCCESS --> REFUND_REQUIRED: distinct capture on superseded attempt -> DUPLICATE_PAID_NEEDS_REFUND
```

**Monotonicity Rule:** Once `PaymentTransaction.status == "SUCCESS"` (or `Registration.payment_status == "PAID"`), **no** late `FAILED`, `USER_CANCELLED`, `EXPIRED`, or `PENDING` callback/webhook may ever downgrade it. A second distinct `easepayid` on a superseded attempt leaves the original receipt intact and marks the late attempt `DUPLICATE_PAID_NEEDS_REFUND` + `needs_reconciliation = True`.

---

## 4. Drop-In Copy-Paste Payment Starter Packs (4 Complete Zero-Gap Packs)

- **[Payment Starter Pack 1 — Core Models, `txnid`, Full `EasebuzzGatewayAdapter` & `MockGatewayAdapter`, `pt_sync` & AES-256-GCM Vault](./templates/backend-payment-engine-complete-pack.md)**
- **[Payment Starter Pack 2 — Pydantic Schemas, Orchestration & Settlement Service, Webhooks/Status/Batch-Settle Routers & Runnable Pytest Suite](./templates/backend-orchestration-schemas-webhooks-and-tests-pack.md)**
- **[Payment Starter Pack 3 — Enterprise Double-Entry Ledger: 5-Key Waterfall, Installments, UGC 5-Slab Refunds, Tally XML & Hybrid Gateway-to-GL Bridge](./templates/erp-ledger-waterfall-refunds-and-tally-pack.md)**
- **[Payment Starter Pack 4 — Complete Frontend Checkout, `PaymentModeSelector`, `PaymentStatusPage`, `MockCheckoutPanel`, Runtime Switcher, 30s Vault, Batch Settle & Admin Payment Engine](./templates/frontend-checkout-status-and-admin-ops-pack.md)**
- **[Fee/GST & Option 4-B Split Core Code](../kalpataru/templates/easebuzz-split-and-fee-engine-pack.md)** · **[PostgreSQL Ledger Triggers & Receipt Counters](../phd/templates/financial-ledger-and-gateway-pack.md)**

---

## 5. Cross-Domain Payment Reuse Matrix

| Payment Concept | Events / Sports Portal | University / School ERP | Clinic / Hospital Billing | Multi-Vendor Marketplace | Club / Society Maintenance |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Base Fee Source** | `Category` / `PublishedForm` | `FeeStructure` + `StudentFeeDue` | Consultation / Lab Tariff | Vendor Order Line Items | Flat Maintenance / Event Pass |
| **Organizer Split Account (`ORGANIZER`)** | Society / Sports Sub-Account | Trust / Department / Hostel Account | Hospital / Specialist Payout | Individual Seller Sub-Merchant | RWA Corpus / Sinking Fund |
| **Platform Leg (`PLATFORM_CONVENIENCE`)** | OnFees Convenience + 18% GST | Gateway Convenience Fee | Platform Booking Fee + GST | Marketplace Commission + GST | Platform Collection Fee + GST |
| **Offline Collection Desk** | Society Office Cash/UPI/NEFT | Accounts Counter Challan/DD/Cheque | Reception Cash/POS/Insurance | COD / Partner Settlement | Society Office Cheque/NEFT |
| **Official Receipt Rule** | Entry fee only (`fee_paise`) | `RCP/{INST}/{SESSION}/{seq:06d}` | Tax Invoice / Bill # | Order Tax Receipt | Society Maintenance Receipt |
| **Post-Payment Accounting** | Channel Breakdown + Batch Settle | Immutable GL + Tally XML + UGC Refunds | Insurance Claims + GL | Vendor Payout Ledger | Society Audit + Bank Recon |

---

## 6. 6-Phase Rapid Payment Implementation Sequence

1. **Core Money & Runtime Config:** Drop in `types.py`, `models.py` (`settlement_accounts`, `payment_fee_configs`, `payment_transactions`, `payment_transaction_items`, `payment_gateway_attempts`, `payment_webhook_events`, `api_idempotency_keys`), `finance_settings` (`0019`), and `config.py` Beta/Prod credential isolation.
2. **Pricing, GST & Split Engine:** Wire `fee_engine.py` (`FLAT`/`PERCENTAGE`/`SLAB` + `18%` GST + `409` drift hash) and Option 4-B `split_engine.py` (omitting `₹0` legs, enforcing exact-paisa sum).
3. **Gateway Adapters, `txnid` & `pt_sync`:** Wire `txnid.py`, `EasebuzzGatewayAdapter` (`additional_charges="0.00"` fallback, `show_payment_mode`, `v2.1/retrieve`), `MockGatewayAdapter`, and `pt_sync.py`.
4. **Callbacks, Webhooks, Status API & Vault:** Mount `/callback/easebuzz/{success|failure}` (`303`), `/webhooks/easebuzz`, `GET /payments/status/{txnid}?refresh=true`, `vault.py` (`AES-256-GCM`), offline desk endpoints, and `POST /finance/settle-batch`.
5. **Frontend Checkout, Status & Admin Consoles:** Ship `feePreview.ts`, `easebuzz.ts` (redirect allowlist), `PaymentModeSelector`, `PaymentStatusPage`, `MockCheckoutPanel`, `AdminPaymentsPage` (live switcher + 30s vault reveal + batch settle), and `AdminPaymentEnginePage` (PT inspector + live S2S reconcile + Option 4-B routing).
6. **Optional ERP Accounting Bridge & Verification Gate:** If `unified-hybrid`, bridge settled PTs into `fees_transactions` via `source_event_key`; run `pytest` payment + concurrency matrix and `onfees-audit.py --track payments` → **`0 FAIL`**.

---

## 7. Ten Non-Negotiable Money-Path Invariants

1. **Zero `float` in Money Math:** Reject `float` and `bool` in `to_decimal()`; use integer paise or `Numeric(12, 2)` + `Decimal("0.01")` `ROUND_HALF_UP` everywhere.
2. **Never Trust Client Amounts or Route Hints:** Recompute every rupee from PostgreSQL on `/quote`, `/initiate`, `/create-order`; verify SHA-512 reverse hash + exact amount + S2S `v2.1/retrieve` on **both** `surl` and `furl`.
3. **Omit Zero-Value Split Legs & Assert Exact Sum:** Never send `0.0` in `split_payments`; assert `sum(legs) == total_payable` down to `Decimal("0.00")` before calling the gateway.
4. **Isolate Beta vs Production Keys & Lock Production:** Separate `EASEBUZZ_BETA_*` and `EASEBUZZ_PROD_*` with env-gated fallback; hard-lock Mock/Beta OFF when `APP_ENV=production` (and return `404` on all `/mock-*` routes when live).
5. **Handle Easebuzz `additional_charges="0.00"` Quirk with `hmac.compare_digest`:** Always compare 128-char hex digests in constant time, retrying empty `additional_charges` when gateway transmits `"0"`, `"0.0"`, or `"0.00"`.
6. **Fresh `txnid` Per Retry & Append-Only Attempts:** Never reuse or delete a `txnid`; mark prior unpaid attempts `SUPERSEDED` so delayed UPI/bank captures settle safely or flag `DUPLICATE_PAID_NEEDS_REFUND`.
7. **Lock Before Checking Status (`FOR UPDATE` + Sorted Advisory Locks):** Prevent double-receipt allocation and deadlocks across concurrent `/verify`, SURL callbacks, and webhooks.
8. **Host-Allowlisted Hosted Redirects:** Validate every redirect URL against `https://pay.easebuzz.in/pay/` or `https://testpay.easebuzz.in/pay/` before `window.location.assign()`.
9. **Official Receipts Print Base Entry Fee Only (When Platform Fee Applies):** Keep convenience fee + GST on checkout quotes, PTs, and split breakdowns; keep organizational receipts clean (`fee_paise`).
10. **Encrypt & Auto-Hide Treasury Bank Secrets:** Encrypt bank account numbers and UPI VPAs with `HKDF-SHA256` + `AES-256-GCM`, gate plaintext reveal behind rate-limited password verification + audit log, and auto-clear from browser state after 30 seconds.
