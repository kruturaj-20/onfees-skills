# Payment Starter Pack 2 — Pydantic Schemas, Orchestration & Settlement Service, Webhooks/Status/Batch-Settle Routers & Runnable Pytest Suite

> **Back to Payments Master:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Pack 1 (Models, Adapters, `txnid`, `pt_sync`, Vault):** [backend-payment-engine-complete-pack.md](./backend-payment-engine-complete-pack.md)

Complete verbatim Pydantic v2 DTOs, checkout initiation (`Idempotency-Key` + `409` drift headers), row-locked idempotent settlement (`FOR UPDATE` + `begin_nested()` + live `v2.1/retrieve` + duplicate-capture detection), `get_public_payment_status(?refresh=true)`, `reconcile_transaction_with_gateway`, `reconcile_and_expire_stale_transactions`, dedicated `surl`/`furl` + `/webhooks/easebuzz` + `/mock-*` + `POST /finance/settle-batch` routers, and a copy-paste runnable Pytest payment suite.

---

## 1. Complete Pydantic v2 Payment Schemas (`payment_engine/schemas.py` & `schemas/payment.py`)

```python
from datetime import datetime
import re
from typing import Any, Literal
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.payment_engine.fee_engine import FeeConfigDocument
from app.payment_engine.types import CheckoutItemKind, FeeBearer, GatewayProvider, PaymentInstrumentMode, SettlementPartyRole

_EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
_CODE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")

class CheckoutItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_kind: CheckoutItemKind
    item_slug: str = Field(..., min_length=1, max_length=120)
    quantity: int = Field(default=1, ge=1, le=20)
    participant_name: str | None = Field(default=None, max_length=120)
    participant_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("item_slug")
    @classmethod
    def _clean_slug(cls, v: str) -> str: return v.strip().lower()

class CheckoutItemQuoteOut(BaseModel):
    item_key: str; item_kind: CheckoutItemKind; item_slug: str; item_ref_id: int
    title: str; participant_name: str; quantity: int
    unit_amount_paise: int; unit_amount_inr: str; line_total_paise: int; line_total_inr: str
    organizer_account_name: str

class ModeFeePreviewOut(BaseModel):
    payment_mode: PaymentInstrumentMode; label: str
    base_amount_inr: str; convenience_fee_inr: str; gst_on_fee_inr: str
    total_convenience_charge_inr: str; total_payable_inr: str
    base_amount_paise: int; convenience_fee_paise: int; gst_on_fee_paise: int; total_payable_paise: int

class SplitLegSummaryOut(BaseModel):
    account_code: str; display_name: str; role: SettlementPartyRole
    amount_inr: str; amount_paise: int; item_keys: list[str]

class CheckoutQuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[CheckoutItemInput] = Field(..., min_length=1, max_length=25)
    payment_mode: PaymentInstrumentMode = PaymentInstrumentMode.UPI

class CheckoutQuoteResponse(BaseModel):
    active_gateway: GatewayProvider; currency: str = "INR"; payment_mode: PaymentInstrumentMode
    fee_bearer: FeeBearer; applied_rule_label: str; gst_percent: str; convenience_fee_refundable: bool
    fee_config_version: int; fee_config_hash: str; items: list[CheckoutItemQuoteOut]
    base_amount_inr: str; convenience_fee_inr: str; gst_on_fee_inr: str; total_convenience_charge_inr: str; total_payable_inr: str
    base_amount_paise: int; convenience_fee_paise: int; gst_on_fee_paise: int; total_payable_paise: int
    split_summary: list[SplitLegSummaryOut]; mode_previews: dict[str, ModeFeePreviewOut]

class CheckoutInitiateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_uuid: uuid.UUID | None = None
    items: list[CheckoutItemInput] = Field(..., min_length=1, max_length=25)
    payment_mode: PaymentInstrumentMode = PaymentInstrumentMode.UPI
    payer_name: str = Field(..., min_length=2, max_length=120)
    payer_mobile: str = Field(..., min_length=10, max_length=20)
    payer_email: str = Field(..., min_length=5, max_length=255)
    payer_flat_no: str | None = Field(default=None, max_length=20)
    expected_total_payable_paise: int | None = Field(default=None, ge=1)
    expected_fee_config_hash: str | None = Field(default=None, max_length=64)
    force_new_attempt: bool = False

    @field_validator("payer_email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        c = v.strip().lower()
        if not _EMAIL_RE.fullmatch(c): raise ValueError("Enter a valid email address.")
        return c

class CheckoutInitiateResponse(BaseModel):
    transaction_uuid: uuid.UUID; txnid: str; attempt_seq: int; gateway: GatewayProvider; payment_mode: PaymentInstrumentMode
    checkout_flow: str; checkout_url: str | None = None; access_key: str | None = None
    gateway_order_id: str | None = None; gateway_key_public: str | None = None; currency: str = "INR"
    base_amount_inr: str; convenience_fee_inr: str; gst_on_fee_inr: str; total_payable_inr: str
    base_amount_paise: int; convenience_fee_paise: int; gst_on_fee_paise: int; total_payable_paise: int
    fee_config_version: int; fee_config_hash: str; split_summary: list[SplitLegSummaryOut]
    reused_attempt: bool = False; quote_expires_at: datetime | None = None

class SubOrderSummary(BaseModel):
    item_kind: str; item_slug: str; title: str; participant_name: str
    quantity: int = 1; unit_amount_paise: int; line_total_paise: int; organizer_account_label: str | None = None

class PaymentStatusCheckResponse(BaseModel):
    txnid: str; transaction_uuid: uuid.UUID | None = None; registration_uuid: uuid.UUID | None = None
    kind: Literal["category", "dynamic_form", "multi_checkout", "unknown"] = "unknown"
    slug: str = ""; title: str = "Payment"
    payment_status: Literal["SUCCESS", "PENDING", "FAILED", "USER_CANCELLED", "EXPIRED"] = "PENDING"
    gateway_status_raw: str | None = None; failure_reason: str | None = None
    amount_paise: int = 0; base_fee_paise: int = 0; convenience_fee_paise: int = 0; gst_on_fee_paise: int = 0
    selected_payment_mode: str = "UPI"; receipt_no: int | None = None
    success_url: str | None = None; retry_url: str = "/"; can_retry: bool = True
    sub_orders: list[SubOrderSummary] = Field(default_factory=list); checked_at: datetime

class AdminUpdateFeeConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=3, max_length=120)
    config: FeeConfigDocument

class AdminCreateSettlementAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(..., min_length=2, max_length=64)
    display_name: str = Field(..., min_length=2, max_length=120)
    easebuzz_account_label: str = Field(default="", max_length=120)
    bank_name: str = Field(default="", max_length=120)
    ifsc_code: str = Field(default="", max_length=11)
    account_number: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=240)
    set_as_default_organizer: bool = False

    @field_validator("code")
    @classmethod
    def _clean_code(cls, v: str) -> str:
        c = v.strip().lower()
        if not _CODE_SLUG_RE.fullmatch(c): raise ValueError("Invalid account code slug.")
        return c

    @field_validator("ifsc_code")
    @classmethod
    def _clean_ifsc(cls, v: str) -> str:
        c = v.strip().upper()
        if c and not _IFSC_RE.fullmatch(c): raise ValueError("Invalid RBI IFSC code.")
        return c

class BatchSettleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payment_method: Literal["EASEBUZZ", "CASH", "CHEQUE", "ALL_UNSETTLED"]
    settlement_reference: str = Field(..., min_length=3, max_length=100)

class MockWebhookSimulateRequest(BaseModel):
    txnid: str = Field(..., min_length=4, max_length=100)
    outcome: Literal["success", "failure", "userCancelled"] = "success"
    event_id: str | None = Field(default=None, max_length=128)
    easepayid: str | None = Field(default=None, max_length=100)
```

---

## 2. Core Settlement, Webhook Dedupe, Live S2S Reconcile & Stale Sweeper (`payment_engine/service.py`)

```python
from datetime import UTC, datetime, timedelta
import hashlib, hmac, json, logging
from typing import Any
import uuid
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)

def _append_note(existing: str | None, note: str) -> str:
    return note[:300] if not existing else f"{existing} | {note}"[:300]


async def apply_verified_gateway_outcome(
    db: AsyncSession, *, cb: GatewayCallbackResult, source: str, verify_live_retrieve: bool = False,
) -> tuple[PaymentTransaction, PaymentGatewayAttempt, str]:
    """Row-lock attempt + parent PT (FOR UPDATE), enforce invariants, allocate gapless receipt, and settle idempotently."""
    attempt = (
        await db.execute(
            select(PaymentGatewayAttempt).where(PaymentGatewayAttempt.txnid == cb.txnid)
            .with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if attempt is None:
        raise HTTPException(status_code=404, detail=f"Unknown payment attempt txnid '{cb.txnid}'.")

    tx = (
        await db.execute(
            select(PaymentTransaction).options(selectinload(PaymentTransaction.items))
            .where(PaymentTransaction.id == attempt.transaction_id)
            .with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one()

    if cb.currency.upper() != "INR":
        raise HTTPException(status_code=400, detail="Payment currency mismatch (expected INR).")
    expected_dec = paise_to_decimal(attempt.total_payable_paise)
    if cb.amount != expected_dec:
        tx.needs_reconciliation = True
        tx.reconciliation_note = _append_note(tx.reconciliation_note, f"Amount mismatch on {cb.txnid}: gateway ₹{format_inr_decimal(cb.amount)} vs expected ₹{format_inr_decimal(expected_dec)}.")
        await db.commit()
        raise HTTPException(status_code=400, detail="Payment amount does not match checkout total payable.")

    effective_status = cb.normalized_status
    effective_payment_id = cb.gateway_payment_id or attempt.gateway_payment_id
    effective_actual_mode = cb.actual_payment_mode
    effective_raw_status = cb.raw_status

    # On live browser SURL callbacks, ALWAYS cross-check with Easebuzz v2.1 Retrieve S2S API!
    runtime = await resolve_payment_runtime(db)
    if verify_live_retrieve and runtime.payment_mode == "live" and effective_status == GatewayAttemptStatus.SUCCESS and tx.status != TransactionStatus.SUCCESS.value:
        adapter = get_gateway_adapter(GatewayProvider(attempt.gateway))
        live_check = await adapter.retrieve_transaction_status(
            txnid=attempt.txnid, amount=expected_dec, payer_email=tx.payer_email, payer_phone=tx.payer_mobile,
            gateway_order_id=attempt.gateway_order_id, gateway_payment_id=effective_payment_id,
            key=runtime.easebuzz_key, salt=runtime.easebuzz_salt, retrieve_url=runtime.retrieve_url,
        )
        if live_check.amount is not None and live_check.amount != expected_dec:
            raise HTTPException(status_code=400, detail="Gateway retrieve API reported mismatched amount.")
        effective_status, effective_raw_status = live_check.normalized_status, live_check.raw_status
        if live_check.gateway_payment_id: effective_payment_id = live_check.gateway_payment_id
        if live_check.actual_payment_mode is not None: effective_actual_mode = live_check.actual_payment_mode

    now = datetime.now(UTC)
    if source == "callback": attempt.callback_received_at = now
    elif source == "webhook": attempt.webhook_received_at = now
    attempt.last_verified_at = now
    attempt.gateway_status_raw = (effective_raw_status or "")[:64]
    if cb.error_message: attempt.gateway_error_message = cb.error_message[:300]
    if effective_actual_mode is not None: attempt.actual_payment_mode = effective_actual_mode.value
    attempt.raw_gateway_meta = {**(attempt.raw_gateway_meta or {}), **{k: v for k, v in cb.gateway_meta.items() if v is not None}}
    attempt.updated_at = now

    if effective_status == GatewayAttemptStatus.SUCCESS:
        if tx.status == TransactionStatus.SUCCESS.value and tx.receipt_no is not None:
            if (effective_payment_id and tx.gateway_payment_id == effective_payment_id) or tx.active_txnid == attempt.txnid:
                attempt.status = GatewayAttemptStatus.SUCCESS.value
                if effective_payment_id: attempt.gateway_payment_id = effective_payment_id
                await db.commit()
                return tx, attempt, "already_paid"
            # Distinct second capture on superseded attempt -> flag for automatic refund!
            attempt.status = GatewayAttemptStatus.DUPLICATE_PAID_NEEDS_REFUND.value
            attempt.gateway_payment_id = effective_payment_id
            tx.needs_reconciliation = True
            tx.reconciliation_note = _append_note(tx.reconciliation_note, f"Duplicate capture {effective_payment_id} on superseded txnid {attempt.txnid}; refund required.")
            tx.updated_at = now
            await db.commit()
            return tx, attempt, "duplicate_payment_flagged"

        mode_mismatch = effective_actual_mode is not None and effective_actual_mode.value != attempt.payment_mode
        try:
            async with db.begin_nested():
                receipt_no = await _allocate_next_receipt_no(db)
                attempt.status, attempt.gateway_payment_id = GatewayAttemptStatus.SUCCESS.value, effective_payment_id
                tx.active_txnid, tx.requested_payment_mode = attempt.txnid, attempt.payment_mode
                tx.actual_payment_mode = effective_actual_mode.value if effective_actual_mode else attempt.payment_mode
                tx.payment_mode_mismatch = mode_mismatch
                tx.base_amount_paise, tx.convenience_fee_paise, tx.gst_on_fee_paise, tx.total_payable_paise = (
                    attempt.base_amount_paise, attempt.convenience_fee_paise, attempt.gst_on_fee_paise, attempt.total_payable_paise,
                )
                tx.gateway_payment_id, tx.receipt_no, tx.status, tx.paid_at = effective_payment_id, receipt_no, TransactionStatus.SUCCESS.value, now
                if mode_mismatch:
                    tx.needs_reconciliation = True
                    tx.reconciliation_note = _append_note(tx.reconciliation_note, f"Mode mismatch: quoted {attempt.payment_mode}, paid via {effective_actual_mode.value}.")
                tx.updated_at = now
                await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            raise HTTPException(status_code=409, detail="Gateway payment ID already applied to another transaction.") from exc

        await db.commit()
        return tx, attempt, "confirmed"

    if effective_status == GatewayAttemptStatus.PENDING:
        if attempt.status not in (GatewayAttemptStatus.SUCCESS.value, GatewayAttemptStatus.DUPLICATE_PAID_NEEDS_REFUND.value):
            attempt.status = GatewayAttemptStatus.PENDING.value
        if tx.status != TransactionStatus.SUCCESS.value and tx.active_txnid == attempt.txnid:
            tx.status, tx.updated_at = TransactionStatus.PENDING.value, now
        await db.commit()
        return tx, attempt, "pending"

    target = effective_status.value if effective_status in (GatewayAttemptStatus.USER_CANCELLED, GatewayAttemptStatus.EXPIRED) else GatewayAttemptStatus.FAILED.value
    if attempt.status not in (GatewayAttemptStatus.SUCCESS.value, GatewayAttemptStatus.DUPLICATE_PAID_NEEDS_REFUND.value):
        attempt.status = target
    if tx.status != TransactionStatus.SUCCESS.value and tx.active_txnid == attempt.txnid:
        tx.status, tx.updated_at = target, now
    await db.commit()
    return tx, attempt, ("user_cancelled" if effective_status == GatewayAttemptStatus.USER_CANCELLED else "failed")


async def process_easebuzz_callback_or_webhook(
    db: AsyncSession, *, payload: dict[str, Any], source: str, explicit_event_id: str | None = None,
) -> dict[str, Any]:
    runtime, provider = await resolve_active_runtime_and_provider(db)
    adapter = get_gateway_adapter(provider)
    try:
        cb = adapter.verify_callback_payload(payload, key=runtime.easebuzz_key, salt=runtime.easebuzz_salt) if provider == GatewayProvider.EASEBUZZ else adapter.verify_callback_payload(payload)
    except GatewayIntegrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if source == "webhook":
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        payload_hash = hashlib.sha256(canonical).hexdigest()
        event_id = ((explicit_event_id or "").strip() or f"eb:{cb.txnid}:{cb.raw_status.lower()}:{cb.gateway_payment_id or payload_hash[:16]}")[:128]
        inserted = (
            await db.execute(
                pg_insert(PaymentWebhookEvent)
                .values(event_id=event_id, event_type=f"easebuzz.{cb.raw_status.lower() or 'unknown'}"[:64], payload_hash=payload_hash, processed_at=datetime.now(UTC))
                .on_conflict_do_nothing(index_elements=["event_id"]).returning(PaymentWebhookEvent.id)
            )
        ).scalar_one_or_none()
        if inserted is None:
            await db.rollback()
            return {"status": "duplicate_ignored", "event_id": event_id, "txnid": cb.txnid, "processed": False}

    tx, attempt, outcome = await apply_verified_gateway_outcome(db, cb=cb, source=source, verify_live_retrieve=(source == "callback"))
    return {
        "status": outcome, "transaction_uuid": str(tx.uuid), "txnid": attempt.txnid,
        "transaction_status": tx.status, "receipt_no": tx.receipt_no, "gateway_payment_id": tx.gateway_payment_id,
        "payment_mode_mismatch": tx.payment_mode_mismatch, "needs_reconciliation": tx.needs_reconciliation, "processed": True,
    }


async def reconcile_and_expire_stale_transactions(db: AsyncSession) -> int:
    """NEVER expire a live initiated order without querying Easebuzz Retrieve API v2.1 first!"""
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(minutes=settings.pending_order_ttl_minutes)
    stale_rows = (
        await db.execute(
            select(PaymentTransaction).options(selectinload(PaymentTransaction.attempts))
            .where(PaymentTransaction.status.in_(["QUOTED", "INITIATED", "PENDING"]), PaymentTransaction.updated_at < cutoff)
            .limit(50)
        )
    ).scalars().all()
    processed, now = 0, datetime.now(UTC)
    for tx in stale_rows:
        if settings.payment_mode == "live" and tx.attempts:
            try:
                rec = await reconcile_transaction_with_gateway(db, transaction_uuid=tx.uuid)
                if rec.current_status == TransactionStatus.SUCCESS.value:
                    processed += 1
                    continue
            except Exception:
                continue  # Leave pending rather than erroneously expiring if gateway is unreachable
        tx.status, tx.updated_at = TransactionStatus.EXPIRED.value, now
        for att in tx.attempts:
            if att.status in ("CREATED", "INITIATED", "PENDING"):
                att.status, att.updated_at = GatewayAttemptStatus.EXPIRED.value, now
        processed += 1
    return processed
```

---

## 3. Complete Webhooks, Mock Helpers & Batch Bank Settlement Routers

```python
# backend/app/routers/webhooks.py
@router.post("/api/v1/webhooks/easebuzz")
async def easebuzz_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    ct = (request.headers.get("content-type") or "").lower()
    payload = await request.json() if "application/json" in ct else {str(k): str(v) for k, v in (await request.form()).multi_items()}
    header_event_id = request.headers.get("x-easebuzz-event-id") or request.headers.get("x-webhook-event-id")
    return await process_easebuzz_callback_or_webhook(db, payload=payload, source="webhook", explicit_event_id=header_event_id)

@router.post("/api/v1/webhooks/easebuzz/simulate-mock")
async def simulate_mock_webhook(payload: MockWebhookSimulateRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    runtime = await resolve_payment_runtime(db)
    if runtime.payment_mode != "mock":
        raise HTTPException(status_code=404, detail="Not found.")
    signed = await build_mock_signed_single_easebuzz_payload(db, txnid=payload.txnid, outcome=payload.outcome, easepayid=payload.easepayid)
    return await process_easebuzz_callback_or_webhook(db, payload=signed.model_dump(), source="webhook", explicit_event_id=payload.event_id)

# backend/app/routers/payments.py — Dev/Test Mock Helpers (STRICTLY 404 when live!)
@router.post("/api/v1/payments/mock-sign")
async def mock_sign_payment(payload: MockSignRequest, db: AsyncSession = Depends(get_db)):
    runtime = await resolve_payment_runtime(db)
    if runtime.payment_mode != "mock":
        raise HTTPException(status_code=404, detail="Not found.")
    return await build_mock_signed_single_easebuzz_payload(db, txnid=payload.txnid, outcome="success")

@router.post("/api/v1/payments/mock-fail")
async def mock_fail_payment(payload: MockFailRequest, db: AsyncSession = Depends(get_db)):
    runtime = await resolve_payment_runtime(db)
    if runtime.payment_mode != "mock":
        raise HTTPException(status_code=404, detail="Not found.")
    return await mark_order_failed(db, registration_uuid=payload.registration_uuid, txnid=payload.txnid, reason=payload.reason)

@router.post("/api/v1/payments/mock-pending")
async def mock_pending_payment(payload: MockFailRequest, db: AsyncSession = Depends(get_db)):
    runtime = await resolve_payment_runtime(db)
    if runtime.payment_mode != "mock":
        raise HTTPException(status_code=404, detail="Not found.")
    return await mark_order_pending(db, registration_uuid=payload.registration_uuid, txnid=payload.txnid, reason=payload.reason)

# backend/app/routers/admin.py — Batch Bank Reconciliation (FOR UPDATE)
@router.post("/api/v1/admin/finance/settle-batch", dependencies=[Depends(verify_csrf)])
async def settle_unsettled_batch(payload: BatchSettleRequest, request: Request, admin=Depends(get_current_admin), db: AsyncSession = Depends(get_db)):
    now = datetime.now(UTC)
    stmt = select(Registration).where(Registration.payment_status == "PAID", Registration.settlement_status != "SETTLED_TO_BANK").with_for_update()
    if payload.payment_method != "ALL_UNSETTLED":
        stmt = stmt.where(Registration.payment_method == payload.payment_method)
    rows = (await db.execute(stmt)).scalars().all()
    settled_net = 0
    for reg in rows:
        reg.settlement_status, reg.settlement_reference, reg.settled_at, reg.updated_at = "SETTLED_TO_BANK", payload.settlement_reference, now, now
        settled_net += int(reg.net_amount_paise)
    await db.commit()
    return {"settled_count": len(rows), "settled_net_paise": settled_net, "settlement_reference": payload.settlement_reference, "settled_at": now}
```

---

## 4. Complete Runnable Pytest Payment Invariant Suite (`tests/test_payment_engine.py`)

```python
from decimal import Decimal
from types import SimpleNamespace
import pytest
from app.config import Settings
from app.payment_engine.fee_engine import DEFAULT_FEE_CONFIG_DICT, calculate_fee_breakdown, parse_fee_config
from app.payment_engine.gateways.easebuzz import compute_easebuzz_reverse_hash, sanitize_easebuzz_field, verify_easebuzz_reverse_hash
from app.payment_engine.split_engine import SettlementAccountSpec, SplitItemAllocationInput, allocate_percentage_splits, validate_and_build_splits
from app.payment_engine.txnid import generate_unique_txnid, validate_txnid
from app.payment_engine.types import FeeCalculationError, GatewayProvider, PaymentInstrumentMode, SettlementPartyRole, SplitValidationError
from app.services.payments import resolve_payment_runtime_from_settings


def test_decimal_fee_engine_modes_slabs_bearer_and_float_rejection():
    cfg = parse_fee_config(DEFAULT_FEE_CONFIG_DICT)
    upi = calculate_fee_breakdown(base_amount=Decimal("1000.00"), payment_mode=PaymentInstrumentMode.UPI, config=cfg)
    assert (upi.convenience_fee, upi.gst_on_fee, upi.total_payable_paise) == (Decimal("5.00"), Decimal("0.90"), 100590)
    cc = calculate_fee_breakdown(base_amount=Decimal("1000.00"), payment_mode=PaymentInstrumentMode.CREDIT_CARD, config=cfg)
    assert (cc.convenience_fee, cc.gst_on_fee, cc.total_payable_paise) == (Decimal("15.00"), Decimal("2.70"), 101770)
    merchant_cfg = parse_fee_config({**DEFAULT_FEE_CONFIG_DICT, "fee_bearer": "MERCHANT"})
    absorbed = calculate_fee_breakdown(base_amount="1000.00", payment_mode=PaymentInstrumentMode.CREDIT_CARD, config=merchant_cfg)
    assert absorbed.total_payable == Decimal("1000.00") and absorbed.estimated_merchant_fee == Decimal("17.70")
    with pytest.raises(FeeCalculationError):
        calculate_fee_breakdown(base_amount=1000.0, payment_mode=PaymentInstrumentMode.UPI, config=cfg)  # type: ignore[arg-type]


def test_option_4b_splits_omit_zero_leg_block_platform_item_and_reconcile_pct():
    org = SettlementAccountSpec(1, "org-main", "Main", SettlementPartyRole.ORGANIZER, True, "eb_org_main")
    plat = SettlementAccountSpec(2, "platform", "Platform", SettlementPartyRole.PLATFORM_CONVENIENCE, True, "eb_plat")
    zero_plan = validate_and_build_splits(
        items=[SplitItemAllocationInput("i1", "Event", Decimal("500.00"), org)],
        expected_base_amount=Decimal("500.00"), convenience_charge=Decimal("0.00"), expected_total_payable=Decimal("500.00"),
        platform_convenience_account=plat, gateway=GatewayProvider.EASEBUZZ, strict_gateway_labels=True,
    )
    assert zero_plan.to_easebuzz_split_payments(require_labels=True) == {"eb_org_main": 500.0}
    with pytest.raises(SplitValidationError, match="non-organizer"):
        validate_and_build_splits(
            items=[SplitItemAllocationInput("i1", "Bad", Decimal("500.00"), plat)],
            expected_base_amount=Decimal("500.00"), convenience_charge=Decimal("0.00"), expected_total_payable=Decimal("500.00"),
            platform_convenience_account=plat,
        )
    pct = allocate_percentage_splits(total_amount=Decimal("100.00"), shares_percent=[("a", Decimal("33.33")), ("b", Decimal("33.33")), ("c", Decimal("33.34"))])
    assert sum(a for _, a in pct) == Decimal("100.00")


def test_txnid_pipe_sanitization_and_zero_additional_charges_reverse_hash():
    seen = {validate_txnid(generate_unique_txnid(prefix="ONF26", record_id=i, attempt_seq=1)) for i in range(1, 201)}
    assert len(seen) == 200 and all(len(t) <= 40 for t in seen)
    assert "|" not in sanitize_easebuzz_field("Rohan | Admin\nInject")
    rev = compute_easebuzz_reverse_hash(key="K1", salt="S1", status="success", txnid="ONF26TEST01", amount_str="1005.90", productinfo="Event", firstname="Rohan", email="r@example.com")
    base_payload = {"status": "success", "txnid": "ONF26TEST01", "amount": "1005.90", "productinfo": "Event", "firstname": "Rohan", "email": "r@example.com", "hash": rev}
    assert verify_easebuzz_reverse_hash(base_payload, key="K1", salt="S1") is True
    assert verify_easebuzz_reverse_hash({**base_payload, "additional_charges": "0.00"}, key="K1", salt="S1") is True
    assert verify_easebuzz_reverse_hash({**base_payload, "amount": "1.00"}, key="K1", salt="S1") is False


def test_runtime_mode_key_isolation_and_production_lock():
    legacy_beta = Settings(
        app_env="development", database_url="postgresql+asyncpg://u:p@localhost:5432/t", public_base_url="http://localhost:5173",
        payment_mode="mock", easebuzz_env="test", easebuzz_key="LEGACY_TEST", easebuzz_salt="LEGACY_SALT",
        admin_email="a@t.com", admin_password="TestPassword123!", jwt_secret="super-secure-jwt-secret-key-at-least-32-chars",
    )
    assert legacy_beta.has_easebuzz_credentials("beta") is True
    assert legacy_beta.has_easebuzz_credentials("production") is False  # Zero cross-env key bleed!

    prod = Settings(
        app_env="production", database_url="postgresql+asyncpg://u:p@db:5432/p", public_base_url="https://app.onfees.com",
        payment_mode="live", easebuzz_env="prod", easebuzz_prod_key="LIVE_K", easebuzz_prod_salt="LIVE_S",
        admin_email="a@onfees.com", admin_password="ProdPassword2027!", jwt_secret="super-secure-prod-jwt-secret-key-32-chars", cookie_secure=True,
    )
    assert prod.mock_toggle_allowed is False
    rt = resolve_payment_runtime_from_settings(prod, SimpleNamespace(use_mock_payment=True, payment_target_env="beta"))  # type: ignore[arg-type]
    assert rt.use_mock_payment is False and rt.effective_payment_type == "production" and rt.checkout_base_url == "https://pay.easebuzz.in/pay"
```
