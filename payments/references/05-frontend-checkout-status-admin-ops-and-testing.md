# Payment Ref 05 — Frontend Checkout, `PaymentStatusPage`, Mock Panel, Admin Payment Ops & Money-Path Testing

> **Back to Payments Master:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Frontend Starter Pack:** [frontend-checkout-status-and-admin-ops-pack.md](../templates/frontend-checkout-status-and-admin-ops-pack.md)

---

## 1. Frontend Checkout & Payment Status Architecture

### A. Zero-Float Fee Preview (`lib/feePreview.ts` + `PaymentModeSelector.tsx`)
- Never compute GST or percentages with raw JS floats (`1000 * 0.015 * 1.18` drifts). Parse fee config strings (`"5.00"`, `"1.50"`, `"18.00"`) via `parseDecimalHundredths()` into integer hundredths and round half-up using integer math:
  `Math.floor((basePaise * rateBps + 5000) / 10000)`.
- Render `PaymentModeSelector` as a 4-option accessible `<fieldset>` radio card grid (`UPI`, `NETBANKING`, `DEBIT_CARD`, `CREDIT_CARD`) reading live `fee_config` from `/api/v1/branding` (or `/api/v1/checkout/catalog`), showing per-card `+₹5.90` / `+1.5% + GST` badges and an itemized breakdown (`Entry Fee`, `Convenience Fee + 18% GST`, `Total Payable` in `.tabular-mono`).
- **409 Price-Drift Handling:** When `/create-order` or `/checkout/initiate` returns `409` with `X-Updated-Fee-Paise` / `X-Updated-Total-Paise`, refetch branding/catalog, highlight the updated total inline, and require an explicit re-click before redirecting.

### B. Host-Allowlisted Hosted Redirect & Checkout v2 SDK (`lib/easebuzz.ts`)
- **Primary Live Flow (Split-Payment Full-Page Redirect):** `redirectToEasebuzzCheckout({ accessKey, env, checkoutUrl })` validates that the target starts strictly with `https://pay.easebuzz.in/pay/` or `https://testpay.easebuzz.in/pay/` before calling `window.location.assign(candidate)`.
- **Optional Popup SDK (`openEasebuzzCheckout`):** Dynamically injects `easebuzz-checkout-v2.min.js` **only** when `payment_mode === 'live'`, never in mock mode (zero third-party script leaks in local/CI).
- **Nginx CSP Alignment:** Allow `script-src 'self' https://ebz-static.s3.ap-south-1.amazonaws.com` and `frame-src`/`connect-src` for `https://pay.easebuzz.in https://testpay.easebuzz.in`.

### C. 6-State Post-Redirect Recovery Page (`pages/PaymentStatusPage.tsx`)
Mounted at `/register/payment-status?status=...&txnid=...&slug=...&reason=...`:
- Immediately queries `GET /api/v1/payments/status/{txnid}` (no live upstream hit on initial load; does not retry on `404`).
- Displays 6 clear semantic states (`SUCCESS`, `PENDING`, `USER_CANCELLED`, `EXPIRED`, `FAILED`, `ERROR`) with `txnid`, PT short reference (`transaction_uuid.slice(0, 8)`), payment mode, total payable, gateway message, and `sub_orders` line items.
- **`PENDING` UX:** Explicitly advises *"Please do not pay again immediately"* and renders **"Check Payment Status Now"** (`GET /api/v1/payments/status/{txnid}?refresh=true`). If Easebuzz confirms capture, navigates directly to `fresh.success_url` (`replace: true`).
- **`FAILED | USER_CANCELLED | EXPIRED` UX:** Renders **"Retry Payment"** (`retry_url` → `/register/{slug}?payment=failed`, preserving draft details) plus **"Recover Receipt"** (`/recover`).

### D. Realistic Local Mock Gateway Panel (`components/MockCheckoutPanel.tsx`)
- Opens in a native `<dialog>` via `showModal()` with live 10-minute session countdown, real-time convenience fee recalculation when switching tabs (`UPI / QR`, `NetBanking`, `Debit Card`, `Credit Card`), simulated UPI QR + VPA collect approval, Card + accessible 3DS 6-digit OTP (`autoComplete="one-time-code"`, hint placed *above* input), NetBanking bank selector, and explicit triggers for **Success** (`/mock-sign` → `/verify`), **Failure/Decline** (`/mock-fail`), and **Pending** (`/mock-pending` → `/register/payment-status?status=pending`).

---

## 2. Admin Treasury & Payment Engine Consoles

### A. `AdminPaymentsPage.tsx` (Gateway Mode Switcher, AES-256-GCM Bank Vault & Batch Settlements)
1. **Runtime Payment Type Card (`Mock / Beta / Production`):**
   - Native switch toggle (`Use Mock Payment`) + radio cards (`Beta — testpay.easebuzz.in` vs `Production — pay.easebuzz.in`) showing live `Keys Ready` / `Keys Missing` badges from `beta_credentials_configured` / `prod_credentials_configured`.
   - When `mock_toggle_allowed === false` (`APP_ENV=production`), disables Mock & Beta controls with *"Locked OFF in Production"* pill.
   - Displays exact preview redirect target before saving (`PUT /api/v1/admin/finance/settings`) and invalidates `['admin-finance-settings']`, `['admin-dashboard']`, and `['branding']`.
2. **AES-256-GCM Treasury Bank Vault:**
   - Default view shows masked account (`••••••••4321`), IFSC, and masked UPI (`ka••••@icici`).
   - Edit modal validates RBI IFSC (`^[A-Z]{4}0[A-Z0-9]{6}$`), 9–18 digit account number + confirmation match, and never echoes plaintext back on read.
   - **Step-Up Password Reveal Modal:** Posts Admin password to `POST /api/v1/admin/finance/bank-reveal`, starts a **30-second auto-hide countdown**, provides click-to-copy buttons, and wipes revealed state on timeout or unmount.
3. **3-Card Treasury KPI Strip & Batch Settlement Modal:**
   - Gross Confirmed Revenue, Pending Settlement (`unsettled_online_paise + pending_deposit_paise`), and Settled in Bank (`%` progress bar).
   - **Reconcile & Settle** modal submits `POST /api/v1/admin/finance/settle-batch` for `EASEBUZZ | CASH | CHEQUE | ALL_UNSETTLED` with UTR / bank slip ref.

### B. `AdminPaymentEnginePage.tsx` (Unified PT Ledger, Live S2S Reconciler & Option 4-B Routing)
1. **Tab 1 — Unified Transactions & Live Reconcile:**
   - Search by `txnid`, payer, mobile, or `receipt_no`; filter by `status`, `gateway`, and `needs_reconciliation` (surfaces mode-mismatch & duplicate-capture alerts!).
   - Row **Inspect** opens `<AdminModalDialog>` showing frozen fee schedule version/bearer, every Option 4-B split leg (`display_name`, `role`, `easebuzz_account_label`, `amount_inr`), and the full append-only `attempts` history (`#1 SUPERSEDED`, `#2 SUCCESS`, etc.).
   - **Check Live Status** calls `POST /api/v1/admin/payment-engine/transactions/{uuid}/reconcile` against Easebuzz `v2.1/retrieve`.
2. **Tab 2 — Settlement Accounts & Per-Event Routing (Option 4-B):**
   - Shows the fixed global `PLATFORM_CONVENIENCE` account (label editable, non-assignable to events).
   - Lists `ORGANIZER` accounts + inline **+ Add Organizer Account** form (encrypting optional bank account numbers via AES-256-GCM).
   - Per-category and per-published-form dropdowns calling `PATCH /admin/payment-engine/{categories|forms}/.../settlement-account`.

---

## 3. Mandatory Money-Path Verification Matrix (`pytest` + Playwright)

Run all 10 automated checks before claiming any payment build is production-ready:

| # | Test Category | Concrete Assertions Required |
| :--- | :--- | :--- |
| **1** | **Exact Decimal Fee & GST** | UPI flat + 18% GST, NB flat + 18% GST, DC/CC % + 18% GST, multi-tier `SLAB` caps, `MERCHANT` bearer absorption, `float` & `>2`-decimal inputs raise `FeeCalculationError` |
| **2** | **Option 4-B Splits** | Multi-organizer aggregation + platform leg sum == `total_payable`; ₹0 convenience omits platform leg; assigning `PLATFORM_CONVENIENCE` to an event returns `400`; `allocate_percentage_splits` sums to exact `100.00%` |
| **3** | **Unique `txnid` & Crypto** | 200 sequential IDs unique & `<= 40` chars; `|` stripped by `sanitize_easebuzz_field`; reverse hash verified with `additional_charges=""` AND `additional_charges="0.00"`; tampered amount fails |
| **4** | **Runtime Switcher & Key Isolation** | Mock ON overrides target; localhost defaults to `beta`; legacy `easebuzz_env="test"` keys never satisfy `has_easebuzz_credentials("production")`; `APP_ENV=production` locks Mock OFF & rejects toggle (`422`) |
| **5** | **PT Sub-Order Sync (`pt_sync`)** | Single category + dynamic form `/create-order` return `transaction_uuid` + `sub_orders`; retry marks prior attempt `SUPERSEDED`; confirm sets PT `SUCCESS` + matching `receipt_no` |
| **6** | **Dedicated `surl` / `furl` & Status API** | Invalid hash on `surl` → `303 /register/payment-status?status=error`; `pending` → `status=pending`; `userCancelled` → `status=cancelled` (`can_retry=True`); valid `success` → `303 /register/success/{uuid}?token=...`; `GET /payments/status/{txnid}` matches each state |
| **7** | **Concurrency & Double-Pay Race** | Parallel `/verify` + `/webhooks/easebuzz` allocates **1** `receipt_no`; duplicate webhook `event_id` ignored; second capture on superseded `txnid` stamps `DUPLICATE_PAID_NEEDS_REFUND` + `needs_reconciliation=True`; late `failure` never downgrades `PAID` |
| **8** | **Idempotency & Price Drift** | Same `Idempotency-Key` + same payload replays `200`; mutated payload returns `409`; mid-checkout fee edit returns `409` with `X-Updated-Total-Paise` / `X-Updated-Fee-Config-Hash` |
| **9** | **Vault, Receipts & Offline Desk** | Bank vault returns masked digits on `GET`; `bank-reveal` rejects wrong password (`401`) & audits success; official PDF receipt renders `fee_paise` only (excludes convenience/GST); walk-in `CASH`/`DIRECT_BANK` + `settle-batch` work |
| **10** | **ERP Bridge (if Hybrid/ERP)** | `UPDATE`/`DELETE` on `fees_transactions` raises PG trigger error; duplicate `source_event_key` blocked; maker == checker raises DB `CheckConstraint`; `tally_xml` well-formed; `onfees-audit.py --track payments` → `0 FAIL` |

---

## 4. Twelve Battle-Tested Payment Postmortems (Quick Checklist)

1. **Float Drift on GST:** Always use `Decimal` `ROUND_HALF_UP` / integer paise; never JS/Python `float`.
2. **`0.0` Split Leg Rejection:** Omit zero-amount legs before calling Easebuzz `initiateLink`.
3. **Convenience-Fee Mode Arbitrage:** Lock `show_payment_mode` and audit `actual_payment_mode != requested_payment_mode`.
4. **`additional_charges="0.00"` Hash Failure:** Retry empty `additional_charges` when Easebuzz sends zero string.
5. **Pipe Injection in Hash Inputs:** Strip `|` and newlines from payer name/productinfo/UDFs before hashing.
6. **Cross-Site `SameSite=Strict` Callback Breakage:** Stateless SHA-512 + S2S `v2.1/retrieve` + `303` with 15m HMAC token.
7. **SURL Route Spoofing:** Never trust `/callback/easebuzz/success` without hash + live Retrieve verification.
8. **Beta/Prod Key Bleed:** Separate `EASEBUZZ_BETA_*` and `EASEBUZZ_PROD_*` with env-gated fallback & `APP_ENV=production` lock.
9. **Webhook vs `/verify` Double Receipt:** Row-lock (`FOR UPDATE`) registration + PT + `counters` before checking `PAID`.
10. **Orphaned Delayed Retry Captures:** Never overwrite `txnid`; preserve append-only attempt rows and flag `DUPLICATE_PAID_NEEDS_REFUND`.
11. **Official Receipt Overstatement:** Print `fee_paise` only on official organizational receipts when convenience fee settles to platform.
12. **Open Redirect via Gateway URL:** Enforce strict host allowlist (`pay.easebuzz.in/pay/`, `testpay.easebuzz.in/pay/`) before `window.location.assign()`.
