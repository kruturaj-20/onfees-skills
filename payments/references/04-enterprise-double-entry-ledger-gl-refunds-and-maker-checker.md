# Payment Ref 04 — Enterprise Double-Entry Ledger, 5-Key Waterfall, Installments, UGC Refunds, GL/Tally XML & Bank Maker-Checker

> **Back to Payments Master:** [../BLUEPRINT.md](../BLUEPRINT.md) • **SQL Triggers & Gateway Starter Pack:** [../../phd/templates/financial-ledger-and-gateway-pack.md](../../phd/templates/financial-ledger-and-gateway-pack.md) • **Full PhD Finance Reference:** [../../phd/references/03-double-entry-fees-gl-payments-banks.md](../../phd/references/03-double-entry-fees-gl-payments-banks.md)

Activate this layer whenever your application requires **institutional accounting, installment plans, late fees, maker-checker waivers/refunds, General Ledger (GL) posting, Tally XML export, or dual-control bank accounts** — either standalone (`erp-ledger`) or bridged directly to Kalpataru's online checkout engine (`unified-hybrid`).

---

## 1. Immutable Double-Entry Fee Ledger (`fees_transactions`)

1. **Tenant Isolation & Single Lifecycle Account:** Every finance table carries an indexed `institute_id` protected by `ENABLE` + `FORCE ROW LEVEL SECURITY`. One `fee_accounts` wallet follows a payer across stages (e.g. applicant → enrolled student).
2. **PostgreSQL Append-Only Trigger (`prevent_fees_ledger_mutation`):**
   - `BEFORE UPDATE OR DELETE` trigger on `fees_transactions` and `fees_logs` raises an exception on any mutation or delete. Corrections are posted strictly via compensating `DISCOUNT`, `WAIVER`, `REFUND`, or `REVERSAL` rows (`reversal_of_id`).
   - `CHECK (amount >= 0)` (`ck_fees_transactions_amount_nonneg`) + partial unique index `ux_fees_transactions_source_event_key ON (source_event_key) WHERE source_event_key IS NOT NULL`.
3. **Derived Balance Only:** Outstanding balance is always computed as `SUM(INCREASE rows) - SUM(DECREASE rows)` — never trusted from a mutable cached counter alone.

---

## 2. Deterministic 5-Key Payment Allocation Waterfall (`fee_posting_service.py`)

When an online capture or offline challan arrives for an account with multiple open fee dues:
1. Lock unpaid `StudentFeeItem` / `StudentFeeDue` rows with `SELECT ... FOR UPDATE`.
2. Sort open items by strict 5-tuple priority:
   ```python
   (
       0 if item.id in selected_item_ids else 1,  # 1. Explicit payer/cashier selection
       0 if item.is_overdue else 1,               # 2. Overdue items first
       item.due_date,                             # 3. Earliest due date ASC
       item.fee_head.payment_priority,            # 4. Head priority (e.g. Tuition before Misc) ASC
       item.id,                                   # 5. Deterministic tie-breaker ASC
   )
   ```
3. Allocate funds sequentially; any unallocatable excess is parked into `unallocated_exception_amount` (`posting_status = "EXCEPTION"`) or credited to `FeeAdvance` (excess liability wallet) — never silently dropped.

---

## 3. Versioned Fee Structures, `2..12` Installments, Dual Late Fees & Waivers

- **Draft-Only Structure Edits & Retroactive Unpaid Sync:**
  - Active `FeeStructure` rows are immutable (at most one active per scope via `NULLS NOT DISTINCT` partial unique index); edits clone to `version + 1`.
  - `POST /structures/{id}/sync-unpaid` propagates price changes **only** to untouched unpaid dues (`paid_amount == 0`, skipping custom installment plans) via append-only `CHARGE` (`delta > 0`) or `DISCOUNT` (`delta < 0`) ledger rows.
- **Fixed `2..12` Installment Engine:**
  - Splits an unpaid `source_due_id` into `2..12` installments (`abs(sum - expected) <= ₹0.05`, marking source due cancelled).
  - **Stage-Gate Invariant:** Attaches `stage_gate_code` / `blocks_stage_gate` **ONLY to Installment #1 (`idx == 1`)** so paying the first installment unlocks enrollment/progression while keeping remaining installments due on schedule.
- **Dual Late-Fee & Milestone Fine Engine:**
  - **Overdue Fee Job:** Supports `NONE | FLAT | PER_DAY | PER_MONTH (ceil(days/30)) | PERCENTAGE`, capped at `late_rule_cap` minus `FeeLateWaiver`s, and automatically paused when `billing_status == "ON_LEAVE"`.
  - **Milestone Late-Submission Fines:** Auto-posts `FINE` (`INCREASE`, e.g. `₹10.00/day`) when compliance deliverables miss `grace_due_at`.
- **Maker-Checker & Batch Waivers:**
  - Individual waivers follow `/desk/waivers/request` → `/decide` (`ck_fee_adjustments_maker_checker` blocks self-approval); batch admin waivers support `LATE_FEE_ONLY | FULL_DUE | CUSTOM` while preserving `original_late_fee_amount`.

---

## 4. Maker-Checker Refunds, UGC 5-Slab Formula & Payment Reversals

- **DB Self-Approval Prevention:** `ck_fee_adjustments_maker_checker` and `ck_payment_refunds_maker_checker` enforce `requested_by_user_id != approved_by_user_id` at PostgreSQL level.
- **UGC 5-Slab Withdrawal Refund Matrix (relative to `last_date_of_admission`):**
  | Days Relative to Cut-Off | Refund % | Processing Fee Rule |
  | :--- | :--- | :--- |
  | `>= 15 days` before | **100%** | `₹0` (full refund) |
  | `< 15 days` before | **90%** | Deduct `min(deduction, ₹1,000)` processing fee |
  | `<= 15 days` after | **80%** | Deduct `min(deduction, ₹1,000)` processing fee |
  | `16..30 days` after | **50%** | Deduct `min(deduction, ₹1,000)` processing fee |
  | `> 30 days` after | **0%** | Non-refundable (except `DEPOSIT` heads) |
- **Deposit Isolation:** `DEPOSIT` heads (e.g. `CAUTION_DEPOSIT`) are always **100% refundable** (`DEPOSIT_REFUND`) without reopening tuition balances.
- **Payment Reversal Guard:** `reverse_payment` is hard-blocked (`409`) if any refund already references the payment; otherwise it posts an immutable `REVERSAL` row and marks the receipt `VOID`.

---

## 5. Chart of Accounts (14-COA GL), Tally XML Exports & Dual-Layer Bank Maker-Checker

### GL Posting Matrix (`finance_gl_service.py`)
- Activating any `FeeHead` without an active GL mapping raises **`400`**.
- Every `FeesTransaction` stamps immutable `debit_gl_code`, `credit_gl_code`, and `accounting_period_key` (`YYYY-MM`, April–March FY). `CLOSED_LOCKED` periods reject new postings with **`409`**.

| Ledger Event | Debit GL | Credit GL |
| :--- | :--- | :--- |
| `CHARGE` (Invoice / Demand) | `110301` (Accounts Receivable) | `41xxxx` (Fee Revenue Head) |
| `PAYMENT` (Online Gateway) | `110201` (PG Clearing Account) | `41xxxx` (or `110301` Receivable) |
| `PAYMENT` (Offline Cash/Bank/Cheque) | `110101` (Cash / Bank Account) | `41xxxx` (or `110301` Receivable) |
| `WAIVER` / `DISCOUNT` | `510101` (Concessions & Waivers) | `41xxxx` |
| `FINE` / `LATE_FEE` | `110301` (Accounts Receivable) | `420101` (Late Fee Income) |
| `REFUND` (Fee / Deposit) | `510201` (Refunds) or `210101` (Deposits) | `110101` (Bank Payout) |

- **6 Export Formats:** Every GL report (Trial Balance, Day Book, Head-wise Collection, Ageing, Bank Reconciliation) exports in `json`, `csv` (UTF-8 BOM + formula-safe), `xlsx`, `pdf`, `sql`, and **`tally_xml`** (`<ENVELOPE>...<TALLYMESSAGE><VOUCHER VCHTYPE="Journal">`).

### Dual-Layer Bank Maker-Checker & 5-Tier Routing Cascade
- Validations: RBI `IFSC` (`^[A-Z]{4}0[A-Z0-9]{6}$`), `MICR` (`^[0-9]{9}$`), `VARCHAR` account number (masked `••••1234` for non-privileged roles).
- Designated `MAKER` creates/amends bank records; distinct `CHECKER` / `SUPER_ADMIN` approves (`requested_by != approved_by`). Post-approval edits to `account_number` or `ifsc_code` stage into `has_pending_amendment` until re-approved; active `is_default` bank cannot be deactivated.
- **5-Tier Effective Bank Account Cascade:** Form Config override → Fee Structure Item bank → Fee Head default bank → Active Fee Structure bank → Institute `APPROVED` `is_default` bank.

---

## 6. Unified Hybrid Bridge: Kalpataru Gateway Capture → PhD Double-Entry Ledger

When combining **Kalpataru's online split-payment checkout** (`paise`) with **PhD's double-entry GL ledger** (`Numeric(12, 2)`), execute this exact boundary bridge **inside the same DB transaction** right after `apply_verified_gateway_outcome()` confirms a `PaymentTransaction`:

```python
from decimal import Decimal

def paise_to_ledger_numeric(paise: int) -> Decimal:
    return (Decimal(paise) / Decimal(100)).quantize(Decimal("0.01"))

def rupees_to_gateway_paise(amount: Decimal) -> int:
    return int((amount.quantize(Decimal("0.01")) * Decimal(100)).to_integral_exact())
```
- **Idempotency Bridge Key:** Set `FeesTransaction.source_event_key = f"eb:{attempt.txnid}:{attempt.gateway_payment_id}"`. Even if both SURL callback and S2S webhook fire concurrently, PostgreSQL's `ux_fees_transactions_source_event_key` guarantees **at most one** `PAYMENT` ledger entry is ever posted.
- **Amount Posted to Institutional Ledger:** Post `paise_to_ledger_numeric(tx.base_amount_paise)` (`Dr 110201 PG Clearing / Cr 110301 Receivable`) to the student/member fee ledger when `fee_bearer == "PAYER"` — keeping the platform convenience charge + GST isolated on `payment_transactions` & split settlement reports.
- **Bank Settlement Posting:** When Easebuzz settles T+2 (or Admin runs batch settle with UTR), post a clearing journal (`Dr 110101 Bank / Cr 110201 PG Clearing`) referencing the UTR.
