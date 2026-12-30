# Payment Starter Pack 3 — Enterprise Double-Entry Ledger: 5-Key Waterfall, Installments, UGC 5-Slab Refunds, Tally XML & Hybrid Gateway-to-GL Bridge

> **Back to Payments Master:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Reference:** [Ref 04 — Enterprise Ledger, GL, Refunds & Maker-Checker](../references/04-enterprise-double-entry-ledger-gl-refunds-and-maker-checker.md) • **PostgreSQL Immutability Triggers & Receipt Counters:** [../../phd/templates/financial-ledger-and-gateway-pack.md](../../phd/templates/financial-ledger-and-gateway-pack.md)

Drop-in exact-`Decimal` Python implementations of OnFees PhD's institutional accounting engine + the idempotent `paise → Numeric(12, 2)` bridge from Kalpataru's online gateway captures into an immutable double-entry General Ledger.

---

## 1. Deterministic 5-Key Payment Allocation Waterfall (`fee_posting_service.py`)

```python
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

Q2 = Decimal("0.01")
ZERO = Decimal("0.00")

def q2(val: Decimal) -> Decimal:
    return val.quantize(Q2, rounding=ROUND_HALF_UP)

@dataclass
class OpenFeeDue:
    id: int
    fee_head_code: str
    payment_priority: int
    due_date: date
    outstanding_amount: Decimal
    is_deposit: bool = False

@dataclass(frozen=True)
class WaterfallAllocation:
    allocations: list[tuple[int, Decimal]]  # (due_id, allocated_amount)
    unallocated_exception_amount: Decimal
    posting_status: str  # "POSTED" | "EXCEPTION"

def allocate_payment_waterfall(
    *,
    incoming_amount: Decimal,
    open_dues: Iterable[OpenFeeDue],
    selected_due_ids: set[int] | None = None,
    as_of_date: date | None = None,
) -> WaterfallAllocation:
    """Allocate payment across FOR-UPDATE locked dues using the deterministic 5-key OnFees waterfall."""
    today = as_of_date or date.today()
    selected = selected_due_ids or set()
    remaining = q2(incoming_amount)
    if remaining <= ZERO:
        raise ValueError("Incoming payment amount must be strictly > 0.00.")

    ordered = sorted(
        [d for d in open_dues if q2(d.outstanding_amount) > ZERO],
        key=lambda d: (
            0 if d.id in selected else 1,       # 1. Explicit payer/cashier selection
            0 if d.due_date < today else 1,     # 2. Overdue items before upcoming items
            d.due_date,                         # 3. Earliest due date ASC
            d.payment_priority,                 # 4. Head priority ASC (Tuition before Misc)
            d.id,                               # 5. Deterministic tie-breaker ASC
        ),
    )

    allocations: list[tuple[int, Decimal]] = []
    for due in ordered:
        if remaining <= ZERO:
            break
        due_bal = q2(due.outstanding_amount)
        applied = min(remaining, due_bal)
        allocations.append((due.id, applied))
        remaining = q2(remaining - applied)

    return WaterfallAllocation(
        allocations=allocations,
        unallocated_exception_amount=remaining,
        posting_status="EXCEPTION" if remaining > ZERO else "POSTED",
    )
```

---

## 2. Fixed `2..12` Installment Plan Splitter (Stage Gate on Installment #1 Only)

```python
from datetime import timedelta

@dataclass(frozen=True)
class InstallmentSpec:
    installment_no: int
    due_date: date
    amount: Decimal
    stage_gate_code: str | None
    blocks_stage_gate: bool

def split_due_into_installments(
    *,
    total_amount: Decimal,
    count: int,
    first_due_date: date,
    interval_days: int = 30,
    source_stage_gate_code: str | None = None,
    custom_amounts: list[Decimal] | None = None,
) -> list[InstallmentSpec]:
    """Split an unpaid source due into 2..12 installments; attach stage gate ONLY to Installment #1."""
    if not (2 <= count <= 12):
        raise ValueError("Installment count must be between 2 and 12.")
    target = q2(total_amount)
    if target <= ZERO:
        raise ValueError("Source due total must be > 0.00.")

    if custom_amounts is not None:
        if len(custom_amounts) != count:
            raise ValueError("custom_amounts length must equal count.")
        amounts = [q2(a) for a in custom_amounts]
        if any(a <= ZERO for a in amounts):
            raise ValueError("Every installment amount must be > 0.00.")
        if abs(sum(amounts, ZERO) - target) > Decimal("0.05"):
            raise ValueError(f"Installment sum {sum(amounts, ZERO)} differs from {target} by > ₹0.05.")
    else:
        base = q2(target / Decimal(count))
        amounts = [base] * count
        remainder = q2(target - sum(amounts, ZERO))
        amounts[0] = q2(amounts[0] + remainder)  # Deterministic residual on Installment #1

    return [
        InstallmentSpec(
            installment_no=idx,
            due_date=first_due_date + timedelta(days=interval_days * (idx - 1)),
            amount=amt,
            # INVARIANT: Only Installment #1 carries the stage gate so paying #1 unlocks progression!
            stage_gate_code=source_stage_gate_code if idx == 1 else None,
            blocks_stage_gate=bool(source_stage_gate_code) if idx == 1 else False,
        )
        for idx, amt in enumerate(amounts, start=1)
    ]
```

---

## 3. UGC 5-Slab Withdrawal Refund Calculator & Deposit Isolation (`fee_controls_service.py`)

```python
@dataclass(frozen=True)
class UgcRefundCalculation:
    slab_code: str
    refund_percent: Decimal
    gross_refundable_tuition: Decimal
    processing_fee_deducted: Decimal
    net_tuition_refund: Decimal
    deposit_refund: Decimal
    total_refund_payable: Decimal

MAX_UGC_PROCESSING_FEE = Decimal("1000.00")

def compute_ugc_refund_slab(
    *,
    paid_tuition_amount: Decimal,
    paid_deposit_amount: Decimal,
    withdrawal_date: date,
    last_date_of_admission: date,
) -> UgcRefundCalculation:
    """Compute exact UGC 5-slab withdrawal refund + 100% isolated Caution Deposit refund."""
    tuition = q2(paid_tuition_amount)
    deposit = q2(paid_deposit_amount)
    delta_days = (withdrawal_date - last_date_of_admission).days  # negative = before cutoff

    if delta_days <= -15:
        slab, pct, apply_proc = "SLAB_1_100_PCT", Decimal("100.00"), False
    elif delta_days < 0:
        slab, pct, apply_proc = "SLAB_2_90_PCT", Decimal("90.00"), True
    elif delta_days <= 15:
        slab, pct, apply_proc = "SLAB_3_80_PCT", Decimal("80.00"), True
    elif delta_days <= 30:
        slab, pct, apply_proc = "SLAB_4_50_PCT", Decimal("50.00"), True
    else:
        slab, pct, apply_proc = "SLAB_5_0_PCT", Decimal("0.00"), False

    gross_tuition = q2((tuition * pct) / Decimal("100"))
    deduction_raw = q2(tuition - gross_tuition)
    proc_fee = min(deduction_raw, MAX_UGC_PROCESSING_FEE) if apply_proc and gross_tuition > ZERO else ZERO
    net_tuition = max(ZERO, q2(gross_tuition - proc_fee))
    # INVARIANT: DEPOSIT heads are ALWAYS 100% refundable independently of tuition slab!
    return UgcRefundCalculation(
        slab_code=slab, refund_percent=pct, gross_refundable_tuition=gross_tuition,
        processing_fee_deducted=proc_fee, net_tuition_refund=net_tuition,
        deposit_refund=deposit, total_refund_payable=q2(net_tuition + deposit),
    )
```

---

## 4. 14-COA Double-Entry GL Mapper & Tally Prime XML Voucher Generator (`finance_gl_service.py`)

```python
from xml.sax.saxutils import escape as xml_escape

GL_MAP: dict[str, tuple[str, str]] = {
    "CHARGE":          ("110301", "410101"),  # Dr Accounts Receivable / Cr Fee Revenue
    "PAYMENT_ONLINE":  ("110201", "110301"),  # Dr PG Clearing Account / Cr Accounts Receivable
    "PAYMENT_OFFLINE": ("110101", "110301"),  # Dr Cash/Bank Account   / Cr Accounts Receivable
    "PG_SETTLEMENT":   ("110101", "110201"),  # Dr Bank Account        / Cr PG Clearing (on T+2 UTR)
    "WAIVER":          ("510101", "110301"),  # Dr Concessions         / Cr Accounts Receivable
    "LATE_FEE":        ("110301", "420101"),  # Dr Accounts Receivable / Cr Late Fee Income
    "REFUND_FEE":      ("510201", "110101"),  # Dr Fee Refunds         / Cr Bank Payout
    "REFUND_DEPOSIT":  ("210101", "110101"),  # Dr Caution Deposits    / Cr Bank Payout
}

def accounting_period_key(tx_date: date) -> str:
    return tx_date.strftime("%Y-%m")

def build_tally_journal_xml(
    *,
    company_name: str,
    vouchers: list[dict[str, str]],
) -> bytes:
    """Export GL journal postings as import-ready Tally Prime XML (<ENVELOPE>...<VOUCHER VCHTYPE='Journal'>)."""
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<ENVELOPE>",
        "<HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>",
        "<BODY><IMPORTDATA>",
        f"<REQUESTDESC><REPORTNAME>Vouchers</REPORTNAME><STATICVARIABLES><SVCURRENTCOMPANY>{xml_escape(company_name)}</SVCURRENTCOMPANY></STATICVARIABLES></REQUESTDESC>",
        "<REQUESTDATA>",
    ]
    for v in vouchers:
        vdate = xml_escape(v["date_yyyymmdd"])
        vno = xml_escape(v["voucher_no"])
        narration = xml_escape(v["narration"])
        dr_ledger = xml_escape(v["debit_ledger_name"])
        cr_ledger = xml_escape(v["credit_ledger_name"])
        amt = f"{q2(Decimal(v['amount'])):.2f}"
        parts.append(
            f'<TALLYMESSAGE xmlns:UDF="TallyUDF">'
            f'<VOUCHER VCHTYPE="Journal" ACTION="Create">'
            f"<DATE>{vdate}</DATE><VOUCHERTYPENAME>Journal</VOUCHERTYPENAME><VOUCHERNUMBER>{vno}</VOUCHERNUMBER>"
            f"<NARRATION>{narration}</NARRATION>"
            f"<ALLLEDGERENTRIES.LIST><LEDGERNAME>{dr_ledger}</LEDGERNAME><ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE><AMOUNT>-{amt}</AMOUNT></ALLLEDGERENTRIES.LIST>"
            f"<ALLLEDGERENTRIES.LIST><LEDGERNAME>{cr_ledger}</LEDGERNAME><ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE><AMOUNT>{amt}</AMOUNT></ALLLEDGERENTRIES.LIST>"
            f"</VOUCHER></TALLYMESSAGE>"
        )
    parts.append("</REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>")
    return "\n".join(parts).encode("utf-8")
```

---

## 5. Unified Hybrid Bridge: Kalpataru Gateway Capture (`paise`) → PhD Double-Entry Ledger (`Numeric(12, 2)`)

```python
from datetime import UTC, datetime
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

def paise_to_ledger_numeric(paise: int) -> Decimal:
    return (Decimal(paise) / Decimal(100)).quantize(Q2, rounding=ROUND_HALF_UP)

async def post_gateway_capture_to_gl_ledger(
    db: AsyncSession,
    *,
    institute_id: str,
    fee_account_id: str,
    txnid: str,
    easepayid: str,
    base_amount_paise: int,
    receipt_no: str,
    tx_date: date,
) -> bool:
    """Idempotently post an Easebuzz capture into append-only fees_transactions via source_event_key.

    Returns True when a new ledger row was inserted, False when deduplicated on replay.
    NOTE: Posts `base_amount_paise` (never platform convenience fee/GST) to institutional books.
    """
    period = accounting_period_key(tx_date)
    # 1. Verify accounting period is not CLOSED_LOCKED
    locked = (
        await db.execute(
            text("SELECT 1 FROM accounting_periods WHERE institute_id = :inst AND period_key = :pk AND status = 'CLOSED_LOCKED'"),
            {"inst": institute_id, "pk": period},
        )
    ).scalar_one_or_none()
    if locked is not None:
        raise ValueError(f"Accounting period {period} is CLOSED_LOCKED.")

    source_event_key = f"eb:{txnid}:{easepayid}"
    dr_gl, cr_gl = GL_MAP["PAYMENT_ONLINE"]
    amount_inr = paise_to_ledger_numeric(base_amount_paise)

    inserted = (
        await db.execute(
            text(
                """
                INSERT INTO fees_transactions (
                    institute_id, fee_account_id, tx_type, direction, amount,
                    debit_gl_code, credit_gl_code, accounting_period_key,
                    receipt_number, source_event_key, created_at
                )
                VALUES (
                    :inst, :acct, 'PAYMENT', 'DECREASE', :amt,
                    :dr, :cr, :period, :rcp, :sek, :now
                )
                ON CONFLICT (source_event_key) WHERE source_event_key IS NOT NULL DO NOTHING
                RETURNING id
                """
            ),
            {
                "inst": institute_id, "acct": fee_account_id, "amt": amount_inr,
                "dr": dr_gl, "cr": cr_gl, "period": period, "rcp": receipt_no,
                "sek": source_event_key, "now": datetime.now(UTC),
            },
        )
    ).scalar_one_or_none()
    return inserted is not None
```

---

## 6. Runnable Pytest Assertions for ERP Ledger & Hybrid Bridge

```python
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal

def test_waterfall_installments_ugc_refund_and_tally_xml():
    # 1. 5-Key Waterfall: selected > overdue > due_date > priority > id
    dues = [
        OpenFeeDue(id=10, fee_head_code="MISC", payment_priority=5, due_date=date(2026, 6, 1), outstanding_amount=Decimal("500.00")),
        OpenFeeDue(id=11, fee_head_code="TUITION", payment_priority=1, due_date=date(2026, 5, 1), outstanding_amount=Decimal("1000.00")),
    ]
    wf = allocate_payment_waterfall(incoming_amount=Decimal("1600.00"), open_dues=dues, as_of_date=date(2026, 5, 15))
    assert wf.allocations == [(11, Decimal("1000.00")), (10, Decimal("500.00"))]
    assert wf.unallocated_exception_amount == Decimal("100.00") and wf.posting_status == "EXCEPTION"

    # 2. Installment stage gate ONLY on #1
    plan = split_due_into_installments(total_amount=Decimal("10000.00"), count=3, first_due_date=date(2026, 7, 1), source_stage_gate_code="TERM_REG")
    assert sum(i.amount for i in plan) == Decimal("10000.00")
    assert plan[0].blocks_stage_gate is True and plan[1].blocks_stage_gate is False and plan[2].blocks_stage_gate is False

    # 3. UGC 5-slab + 100% Deposit Isolation
    ref = compute_ugc_refund_slab(paid_tuition_amount=Decimal("50000.00"), paid_deposit_amount=Decimal("5000.00"), withdrawal_date=date(2026, 8, 10), last_date_of_admission=date(2026, 8, 1))
    assert ref.slab_code == "SLAB_3_80_PCT" and ref.processing_fee_deducted == Decimal("1000.00")
    assert ref.net_tuition_refund == Decimal("39000.00") and ref.deposit_refund == Decimal("5000.00") and ref.total_refund_payable == Decimal("44000.00")

    # 4. Well-formed Tally XML
    xml_bytes = build_tally_journal_xml(
        company_name="OnFees University",
        vouchers=[{"date_yyyymmdd": "20260810", "voucher_no": "RCP/UNI/26/000001", "narration": "Online Tuition", "debit_ledger_name": "110201 PG Clearing", "credit_ledger_name": "110301 Receivable", "amount": "50000.00"}],
    )
    root = ET.fromstring(xml_bytes)
    assert root.tag == "ENVELOPE"
```
