# Reference 03 — Double-Entry Fee Ledger, Waterfall Posting, Installments, UGC Refunds, GL/Tally Exports, Fellowships & Bank Maker-Checker

> **Starter SQL & Gateway Code:** Copy exact triggers, `receipt_counters` SQL, and `PaymentGateway` classes from [Template Pack B — Financial Ledger & Gateway](./../templates/financial-ledger-and-gateway-pack.md).

---

## 1. Seven Core Financial Invariants & Deterministic Payment Waterfall

1. **Tenant Isolation & Single Wallet:** Every financial table carries `institute_id`. One `fee_accounts` row (`candidate_id` unique, `student_id` linked on conversion) spans the entire lifecycle.
2. **Ledger Is the Only Balance:** `outstanding = SUM(INCREASE) - SUM(DECREASE)` on `fees_transactions` (protected by `prevent_fees_ledger_mutation` trigger, `ck_fees_transactions_amount_nonneg`, and unique `source_event_key`).
3. **Deterministic 5-Key Allocation Waterfall (`fee_posting_service.py`):**
   - Locks unpaid `StudentFeeItem` rows `FOR UPDATE` and allocates incoming money in strict order: `(0 if in selected_ids else 1, 0 if overdue else 1, due_date ASC, FeeHead.payment_priority ASC, id ASC)`. Any excess becomes `unallocated_exception_amount` (`posting_status = "EXCEPTION"`).
4. **Gap-Free Receipts & Bulk ZIP/PDF (`fee_receipt_pdf_generator.py`):**
   - Locks `receipt_counters (series_key, institute_id, last_value)` → `RCP/{INST}/{SESSION}/{seq:06d}` with Indian Crore/Lakh/Thousand words (`_amount_in_words`), singular milestone receipts (`?due_id=...`), QR verification, `5s` live `AdminFeeDashboardPage`, and `POST /api/fees/receipts/bulk-download` (`<=200` receipts as `.zip` or merged `.pdf`).

---

## 2. Retroactive Unpaid Sync, Fixed N-Installments, Dual Late Fees & UGC 5-Slab Refunds

- **Fee Structure Versioning & Retroactive Unpaid Sync (`fees.py`):**
  - Only `DRAFT` structures edit items; active ones clone (`version + 1`). `_sync_structure_unpaid_dues` (`POST /structures/{id}/sync-unpaid`) propagates price updates **only** to unpaid `StudentFeeDue` (`paid_amount == 0`, skipping custom installment plans) via append-only `CHARGE` (`delta > 0`) or `DISCOUNT` (`delta < 0`) ledger rows.
- **Fixed `2..12` Installment Plan Engine (`fee_desk.py`):**
  - Splits an unpaid `source_due_id` (`abs(sum - expected) <= ₹0.05`, cancelling source due) into `2..12` installments; attaches `stage_gate_code` / `blocks_stage_gate` **ONLY to Installment #1 (`idx == 1`)**!
- **Dual Late-Fee + Academic Late-Submission Fine Engine (`late_fee_engine.py`):**
  - **Fee Overdue Job:** Supports `NONE | FLAT | PER_DAY | PER_MONTH (ceil(days/30)) | PERCENTAGE`, capped by `late_rule_cap` minus `FeeLateWaiver`s (paused when `billing_status == "ON_LEAVE"`).
  - **Academic Milestone Fines (`assess_late_submission_fine`):** Auto-charges **`₹10.00/day`** on `LATE_SUBMISSION_FINE` (`FINE` `INCREASE` row) when 6-month RAC reports or >90-day Synopsis uploads miss `grace_due_at`.
  - **Waivers (`fee_desk.py`):** Maker-checker `/desk/waivers/request` → `/decide` AND batch admin `/desk/waivers/batch-grant` (`LATE_FEE_ONLY | FULL_DUE | CUSTOM`), preserving `original_late_fee_amount`.
- **Maker-Checker Controls & UGC 5-Slab Refund Formula (`fee_controls_service.py`):**
  - DB constraints `ck_fee_adjustments_maker_checker` & `ck_payment_refunds_maker_checker` forbid self-approval.
  - **UGC Refund Bands (vs `AcademicSession.last_date_of_admission`):** `>=15d` before = **100%**; `<15d` before = **90%**; `<=15d` after = **80%**; `16..30d` after = **50%**; `>30d` after = **0%** (deducting `min(deduction, ₹1,000)` processing fee on `<100%` slabs).
  - **Deposit Isolation:** `DEPOSIT` heads (`CAUTION_DEPOSIT`) are always **100% refundable** (`DEPOSIT_REFUND`) without reopening tuition balances! `reverse_payment` is blocked if a refund exists, otherwise posts `REVERSAL` and voids the receipt (`VOID`).

---

## 3. OnFees Portal Parity Modules, Fellowships & Direct Fellowship Bypass

- **9 Portal Parity Sub-Modules (`/api/fees/portal/*`):** `FeeGroup` + `FeeGroupMember`, `FeeInvoice` + `FeeInvoiceLine` (`INV-{n:06d}`), `/collect-roster`, `FeeOpeningBalance` (cutover balances), `FeeAdvance` (excess credit liability wallet), `FeeScholarshipRecord` (`book - disburse`), `FeeSettlementBatch` (`UNDER_PROCESS | COMPLETED | EXAM`), and `FeeLedgerMaster` / `FeeMiscType` / `FeeMiscPayment` (`MISC-{n:06d}` challans).
- **Post-Admission Fellowships (`fellowship_service.py`):**
  - 12 seeded Central/State/University schemes; blocks duplicate active claims (`409`); posts GL-stamped `WAIVER` (`approved_by_user_id=None` for system/verifier check-constraint compliance).
  - **Excess Already Paid:** Routes overpayments to `FeeAdvance` (`CREDIT_CARRY_FORWARD`) or `PaymentRefund` (`REFUND_REQUEST`).
  - **Mid-Cycle Stoppage Clawback:** `stop_fellowship_and_reverse_waiver` posts `REVERSAL` (`INCREASE`, `reversal_of_id`) restoring student dues!
  - **Direct Fellowship Bypass (`direct_fellowship_service.py`):** Validates `validity_months` on submit; if `direct_admission == True` and `interview_required == False`, scrutiny approval auto-publishes `CompositeMeritRanking(composite_score=100.00, seat_category_allotted="SUPERNUMERARY")`.

---

## 4. Chart of Accounts (GL), 6-Format Tally XML Exports & Dual-Layer Bank Maker-Checker

1. **14-Account COA, GL Activation Guard & Double-Entry Matrix (`finance_gl_service.py`):**
   - Activating any `FeeHead` without an active GL mapping raises **`400`**.
   - Stamps immutable `debit_gl_code` / `credit_gl_code` + `accounting_period_key` (`YYYY-MM`, `Apr–Mar` FY) on every `FeesTransaction`: `CHARGE` (`Dr 110301 / Cr 41xxxx`), `PAYMENT` (`Dr 110101` offline or `110201` gateway clearing `/ Cr 41xxxx`), `WAIVER` (`Dr 510101 / Cr 41xxxx`), `FINE/LATE_FEE` (`Dr 110301 / Cr 420101`), `REFUND` (`Dr 510201` or `210101` deposit `/ Cr 110101`).
   - `CLOSED_LOCKED` periods reject postings with `409`; `export_finance_report_bytes` exports 5 GL reports in **6 formats: `json`, `csv`, `xlsx`, `pdf`, `sql`, and `tally_xml` (`<ENVELOPE>...<TALLYMESSAGE><VOUCHER VCHTYPE="Journal">`)**!
2. **Dual-Layer Bank Maker-Checker & 5-Tier Settlement Cascade (`bank_account_service.py`):**
   - Validates `IFSC` (`^[A-Z]{4}0[A-Z0-9]{6}$`), `MICR` (`^[0-9]{9}$`), and `VARCHAR` account numbers (`••••1234` masked for non-privileged roles); designated `MAKER` creates/amends while `CHECKER` / `SUPER_ADMIN` approves (`requested_by != approved_by`); active `is_default` account cannot be deactivated/deleted; post-approval `account_number` & `ifsc_code` require staged `has_pending_amendment` review.
   - **5-Tier Live Routing (`resolve_effective_bank_account_id`):** `APPROVED` `AdmissionFormConfig.bank_account_id` → `FeeStructureItem.bank_account_id` → `FeeHead.default_bank_account_id` → active `FeeStructureItem` → institute's `APPROVED` `is_default` bank account.
3. **Progressive Stage-Gate DAG (`stage_gating_service.py`):** `APPLICATION_SUBMIT` → `PRN_ISSUE` / `COURSEWORK_ENROLL` → `COURSEWORK_HALL_TICKET` → `RRC_PRESENTATION` → `TERM_REGISTRATION` → `SYNOPSIS_SUBMISSION` + `PLAGIARISM_CERTIFICATE` → `THESIS_SUBMISSION` → `VIVA_SCHEDULING` → `NO_DUES` (`HOLD` vs time-boxed `OVERRIDE_CLEAR`).
