# Payment Ref 03 — Unified PT Sub-Orders (`pt_sync`), Concurrency Locks, Gapless Receipts, Vault & Admin Reconciliation

> **Back to Payments Master:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Starter Code:** [backend-payment-engine-complete-pack.md](../templates/backend-payment-engine-complete-pack.md)

---

## 1. Unified 5-Table Payment Engine Schema (`payment_engine/models.py`)

| Table | Purpose | Critical Constraints & Partial Unique Indexes |
| :--- | :--- | :--- |
| `settlement_accounts` | Organizer & platform split targets (Option 4-B) | `ck_settlement_accounts_role`, `uq_settlement_accounts_singleton_platform`, `uq_settlement_accounts_default_organizer`; AES-256-GCM `account_number_encrypted` + `last4` |
| `payment_fee_configs` | Versioned convenience fee + GST JSONB schedules | `ck_payment_fee_configs_version_pos`, `uq_payment_fee_configs_active (WHERE is_active = true)` |
| `payment_transactions` | Parent Payment Transaction (PT) header | `ck_pay_tx_total_matches_parts (total = base + conv + gst)`, `uq_pay_tx_gateway_payment_id (WHERE gateway_payment_id IS NOT NULL)`, `active_txnid` unique, `receipt_no` unique, `needs_reconciliation`, `draft_session_token_hash` |
| `payment_transaction_items` | Sub-orders inside a PT (1 item for single orders, N items for cart) | `ck_pay_tx_items_line (line_total = unit * qty)`, `settlement_account_id` (`ON DELETE RESTRICT`), `linked_registration_id` (`SET NULL`), `linked_form_registration_id` (`SET NULL`) |
| `payment_gateway_attempts` | Append-only ledger of every `txnid` minted across retries & mode switches | `txnid` unique, `uq_pay_attempts_gateway_payment_id (WHERE gateway_payment_id IS NOT NULL)`, `split_payload_json`, `callback_received_at`, `webhook_received_at`, `last_verified_at` |

Single-order domain tables (`registrations`, `form_registrations`) also maintain domain-local attempt tables (`registration_payment_attempts`, `form_payment_attempts`) and mirror every write into `payment_transactions` via `pt_sync.py`.

---

## 2. Unified PT + Sub-Order Mirror (`payment_engine/pt_sync.py`)

Keeping a single unified PT view across standalone multi-item carts, single category registrations, and dynamic forms eliminates split-brain finance consoles:

### Function 1: `upsert_pt_and_sub_order_for_single_order(...)`
Called inside `/payments/create-order` and `/public/forms/{slug}/create-order`:
1. Resolves active `PaymentFeeConfig` and `SettlementAccount` (`organizer_account` override or default organizer + fixed platform account) and builds a validated `SplitPlan` snapshot.
2. Searches for an existing `PaymentTransaction` linked via `PaymentTransactionItem.linked_registration_id` or `linked_form_registration_id` (`FOR UPDATE`).
3. If an existing unpaid PT is found:
   - Marks all prior non-terminal attempts (`CREATED | INITIATED | PENDING`) as **`SUPERSEDED`** (never deletes rows!).
   - Updates PT payer fields, active `txnid`, mode, frozen paise breakdown, `fee_config_hash`, and `split_breakdown_json`.
   - Updates the linked `PaymentTransactionItem` sub-order in place and increments `attempt_seq = max + 1`.
4. If no PT exists yet: creates `PaymentTransaction` + linked `PaymentTransactionItem` (`attempt_seq = 1`).
5. Appends a fresh `PaymentGatewayAttempt` (`status="INITIATED"`, storing `txnid`, `gateway_access_key`, `split_payload_json`).

### Function 2: `sync_pt_on_single_order_confirmed(...)`
Called inside `_confirm_registration_paid_in_tx()` and `_confirm_dynamic_form_paid_in_tx()`:
1. Locks `PaymentGatewayAttempt` (`txnid`) and parent `PaymentTransaction` (`FOR UPDATE`).
2. **Case A — PT Already `SUCCESS`:**
   - Same `gateway_payment_id` or same `active_txnid` → idempotent no-op (ensures attempt status = `SUCCESS`).
   - **Different `gateway_payment_id` on a superseded attempt** → stamps late attempt **`DUPLICATE_PAID_NEEDS_REFUND`**, sets `tx.needs_reconciliation = True`, appends detailed reconciliation note citing primary vs duplicate `txnid`/`easepayid`, and preserves original receipt!
3. **Case B — First Confirmation:**
   - Updates attempt → `SUCCESS`, copies winning attempt's frozen numbers + `receipt_no` + `gateway_payment_id` onto PT, sets `tx.status = "SUCCESS"` and `tx.paid_at`.
   - Compares `actual_mode` vs `attempt.payment_mode`; on mismatch sets `tx.payment_mode_mismatch = True`, `tx.needs_reconciliation = True`, and logs a mode-mismatch reconciliation note.

### Function 3: `sync_pt_on_single_order_status(...)`
Called on `PENDING`, `FAILED`, `USER_CANCELLED`, `EXPIRED` callbacks, webhooks, and S2S refreshes:
- Updates attempt timestamps/status/error message (never downgrading `SUCCESS` or `DUPLICATE_PAID_NEEDS_REFUND`).
- Updates parent PT status **only** if `tx.status != "SUCCESS"` **and** `tx.active_txnid == attempt.txnid`.

---

## 3. Concurrency, Race Prevention & Anti-Abuse Playbook

| Threat / Race Condition | Production Mechanism | Exact Implementation Detail |
| :--- | :--- | :--- |
| **Double-click / retry on Pay button** | `ApiIdempotencyKey` (`endpoint`, `idempotency_key`, `payload_hash`, `15m` TTL) | Same key + same SHA-256 payload returns cached `200` response; same key + mutated payload returns **`409 Conflict`** |
| **Concurrent duplicate registration / seat oversell** | Sorted `pg_advisory_xact_lock(hashtext(:key))` | Lock keys sorted alphabetically (`kpl_cat_cap:{id}`, `kpl_reg_flat:...`, `kpl_reg_mob:...`, `kpl_reg_mob_cat:...`) to guarantee **zero PostgreSQL deadlocks** |
| **Webhook vs browser `/verify` double-receipt race** | `SELECT ... FOR UPDATE` on registration + attempt + PT + `counters` | Re-check `payment_status == 'PAID'` **after** acquiring row lock; wrap receipt assignment in `async with db.begin_nested():` catching `IntegrityError` on duplicate `easepayid` |
| **Another browser hijacking an unpaid draft** | `draft_session_token_hash` (`HttpOnly` cookie `kpl_draft_session`) | `SHA-256(token)` stored on `Registration`/`PaymentTransaction`; mismatches on active `<30m` drafts return `409 Conflict` |
| **Abandoned pending orders blocking retries** | `expire_stale_pending_registrations()` | Transitions unpaid `PENDING`/`PROCESSING` records older than `PENDING_ORDER_TTL_MINUTES` (`30m`) to `FAILED`/`CANCELLED` |
| **Same gateway payment applied to two records** | Partial unique index `uq_pay_tx_gateway_payment_id` & `uq_pay_attempts_gateway_payment_id` | PostgreSQL enforces global uniqueness per `(gateway, gateway_payment_id)` where `NOT NULL` |

---

## 4. Gapless Sequential Receipt Allocation (`counters`)

PostgreSQL `SERIAL` / `SEQUENCE` skips numbers whenever a transaction rolls back. Audit-grade portals and ERPs use a locked counter table:
```sql
-- Atomic gap-free increment inside the PAID settlement transaction:
SELECT value FROM counters WHERE name = 'receipt_no' FOR UPDATE;
UPDATE counters SET value = value + 1 WHERE name = 'receipt_no' RETURNING value;
```
- Global receipt counter starts at `1200` → first issued receipt is **`#1201`** (or `RCP/{INST}/{SESSION}/{seq:06d}` in ERP mode).
- Per-category / per-form `sequence_no` (`#1..N`) uses the exact same `FOR UPDATE` counter pattern and is allocated **only upon `PAID` capture** (never on draft creation).

---

## 5. Encrypted Bank Vault, Offline Collection Desk & Admin Reconciliation

### AES-256-GCM Treasury Bank Vault (`services/vault.py`)
- **Key Derivation:** `HKDF-SHA256` from `BANK_VAULT_ENCRYPTION_KEY` (fallback `JWT_SECRET` in dev) with versioned salt & info.
- **Ciphertext Format:** `"v1:" + urlsafe_b64encode(12B_random_nonce + AESGCM.encrypt(nonce, plaintext, AAD))`.
- **Masked Read (`GET /api/v1/admin/finance/settings`):** Returns only `••••••••1234` and `ka••••@icici`. Never exposes bank details on public routes.
- **Step-Up Plaintext Reveal (`POST /api/v1/admin/finance/bank-reveal`):**
  - Rate-limited `5/minute`, requires CSRF + re-entered Admin password verified via Argon2id.
  - Logs `ADMIN_BANK_VAULT_REVEAL` (or `ADMIN_BANK_VAULT_REVEAL_FAILED`) to `audit_logs`.
  - Frontend (`AdminPaymentsPage.tsx`) starts a **30-second countdown timer** and clears decrypted plaintext from React state on timeout **and** component unmount.

### Offline Walk-In Desk & Batch Bank Settlement
- **Direct Registration (`POST /api/v1/admin/registrations/direct`) & Mark Unpaid Paid (`POST /api/v1/admin/registrations/{uuid}/record-payment`):**
  - Supports `DIRECT_BANK`, `DIRECT_UPI`, `CASH`, `CHEQUE` (`convenience_fee_paise = 0`, `gateway_fee_paise = 0`, `net_amount_paise = fee_paise`).
  - `DIRECT_BANK` / `DIRECT_UPI` default to `SETTLED_TO_BANK` immediately; `CASH` / `CHEQUE` start as `PENDING_DEPOSIT`.
  - Allocates gapless `receipt_no` + `sequence_no` inside the same capacity-locked & identity-locked transaction.
- **Batch Bank Settlement (`POST /api/v1/admin/finance/settle-batch`):**
  - Locks all `PAID` rows with `settlement_status != 'SETTLED_TO_BANK'` (`FOR UPDATE`) filtered by `EASEBUZZ | CASH | CHEQUE | ALL_UNSETTLED`, stamps `SETTLED_TO_BANK`, `settlement_reference` (UTR / deposit slip), and `settled_at`, and writes `ADMIN_BATCH_SETTLED` audit log.
- **One-Click Live Gateway Reconciliation (`POST /api/v1/admin/payment-engine/transactions/{uuid}/reconcile`):**
  - For linked single/form PTs, delegates to `get_public_payment_status(db, txnid=latest.txnid, refresh=True)` so **both** the domain registration and parent PT settle atomically.
  - For standalone multi-item PTs, queries Easebuzz `v2.1/retrieve` and feeds the result directly into `apply_verified_gateway_outcome(source="reconcile")`.
