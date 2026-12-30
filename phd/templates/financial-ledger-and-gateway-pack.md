# Template Pack B — Append-Only Financial Ledger SQL, Gap-Free Receipts & Swappable Payment Gateway

Drop these exact SQL migrations and Python classes into any ERP that handles fees, invoices, subscriptions, orders, challans, or payouts.

---

## 1. PostgreSQL Immutability Trigger & Active-Structure Partial Index

Attach this trigger to `fees_transactions` and `fees_logs` so not even application bugs or raw SQL scripts can mutate or delete historical financial rows:

```sql
-- 1. Enforce at most ONE active price structure per scope (NULLS NOT DISTINCT requires PG 15+)
CREATE UNIQUE INDEX IF NOT EXISTS ux_fee_structures_one_active
ON fee_structures (institute_id, academic_session_id, faculty_id, stream_id, programme_mode)
NULLS NOT DISTINCT
WHERE status = 'ACTIVE' AND is_deleted = FALSE;

-- 2. Idempotency key preventing duplicate ledger postings on webhook/network retries
CREATE UNIQUE INDEX IF NOT EXISTS ux_fees_transactions_source_event_key
ON fees_transactions (source_event_key)
WHERE source_event_key IS NOT NULL;

-- 3. Hard append-only trigger blocking UPDATE and DELETE on money & audit tables
CREATE OR REPLACE FUNCTION prevent_fees_ledger_mutation()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'fees ledger tables are append-only: % is not allowed on %', TG_OP, TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_fees_transactions_immutable ON fees_transactions;
CREATE TRIGGER trg_fees_transactions_immutable
    BEFORE UPDATE OR DELETE ON fees_transactions
    FOR EACH ROW EXECUTE PROCEDURE prevent_fees_ledger_mutation();

DROP TRIGGER IF EXISTS trg_fees_logs_immutable ON fees_logs;
CREATE TRIGGER trg_fees_logs_immutable
    BEFORE UPDATE OR DELETE ON fees_logs
    FOR EACH ROW EXECUTE PROCEDURE prevent_fees_ledger_mutation();

-- 4. Append-only audit protection on permanent communication/chat records (blocks hard DELETE & soft-delete)
CREATE OR REPLACE FUNCTION prevent_supervision_chat_delete()
RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'supervision_chat_messages is append-only: DELETE is prohibited';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.is_deleted IS TRUE AND COALESCE(OLD.is_deleted, FALSE) IS FALSE THEN
        RAISE EXCEPTION 'supervision_chat_messages cannot be soft-deleted';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_prevent_supervision_chat_delete ON supervision_chat_messages;
CREATE TRIGGER trg_prevent_supervision_chat_delete
    BEFORE DELETE OR UPDATE ON supervision_chat_messages
    FOR EACH ROW EXECUTE PROCEDURE prevent_supervision_chat_delete();
```

---

## 2. Gap-Free Sequential Receipt Counter (`receipt_counters`: `series_key, institute_id, last_value`)

PostgreSQL `SERIAL` / `SEQUENCE` skips numbers on rolled-back transactions, which financial auditors flag. Use `receipt_counters (series_key VARCHAR(150) PK, institute_id UUID NOT NULL, last_value INTEGER NOT NULL DEFAULT 0)` locked inside the payment settlement transaction:

```python
async def next_gap_free_receipt_number(
    db: AsyncSession,
    *,
    institute_id: uuid.UUID,
    institute_code: str,
    session_code: str,
) -> str:
    series_key = f"{institute_id}:{session_code}"
    await db.execute(
        text(
            """
            INSERT INTO receipt_counters (series_key, institute_id, last_value)
            VALUES (:sk, :inst, 0)
            ON CONFLICT (series_key) DO NOTHING
            """
        ),
        {"sk": series_key, "inst": institute_id},
    )
    next_no = (
        await db.execute(
            text(
                """
                UPDATE receipt_counters
                SET last_value = last_value + 1
                WHERE series_key = :sk
                RETURNING last_value
                """
            ),
            {"sk": series_key},
        )
    ).scalar_one()
    return f"RCP/{institute_code.upper()}/{session_code}/{int(next_no):06d}"
```

---

## 3. Swappable 4-Method `PaymentGateway` ABC + HMAC `MockPaymentGateway`

Business services (`payment_service.py`) ONLY call `get_payment_gateway()`. Even in mock mode, checkout results are HMAC-SHA256 signed on the backend so client scripts cannot spoof `status="SUCCESS"`:

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import datetime, hashlib, hmac, uuid
from typing import Any, Dict, Optional
from app.core.config import settings

STATUS_SUCCESS = "SUCCESS"
STATUS_FAILED = "FAILED"
STATUS_CANCELLED = "CANCELLED"


@dataclass
class VerificationResult:
    authentic: bool
    order_ref: Optional[str] = None
    status: Optional[str] = None
    provider_txn_id: Optional[str] = None
    error_message: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)


class PaymentGateway(ABC):
    provider_name: str = "abstract"

    @abstractmethod
    async def create_order(self, amount: float, currency: str, receipt: str) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_checkout(self, order_ref: str, amount: float, currency: str, customer: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def verify_payment(self, order_ref: str, payload: Dict[str, Any]) -> VerificationResult: ...

    @abstractmethod
    async def handle_callback(self, payload: Dict[str, Any], headers: Dict[str, str]) -> VerificationResult: ...


class MockPaymentGateway(PaymentGateway):
    provider_name = "mock"

    def __init__(self, secret: Optional[str] = None):
        self._secret = (secret or settings.MOCK_GATEWAY_SECRET).encode()

    def _sign(self, order_ref: str, status: str, provider_txn_id: str) -> str:
        return hmac.new(self._secret, f"{order_ref}|{status}|{provider_txn_id}".encode(), hashlib.sha256).hexdigest()

    def simulate_provider_result(self, order_ref: str, action: str) -> Dict[str, Any]:
        status = {"success": STATUS_SUCCESS, "fail": STATUS_FAILED, "cancel": STATUS_CANCELLED}[action]
        txn_id = f"TXN-MOCK-{uuid.uuid4().hex[:10].upper()}"
        return {"order_ref": order_ref, "status": status, "provider_txn_id": txn_id, "signature": self._sign(order_ref, status, txn_id)}

    async def create_order(self, amount: float, currency: str, receipt: str) -> Dict[str, Any]:
        now = datetime.datetime.now(datetime.timezone.utc)
        return {"order_ref": f"ORD-{now.year}-{uuid.uuid4().hex[:10].upper()}", "amount": amount, "currency": currency, "receipt": receipt}

    async def get_checkout(self, order_ref: str, amount: float, currency: str, customer: Dict[str, Any]) -> Dict[str, Any]:
        return {"checkout_type": "mock", "test_mode": True, "order_ref": order_ref, "amount": amount, "currency": currency}

    async def verify_payment(self, order_ref: str, payload: Dict[str, Any]) -> VerificationResult:
        status = str(payload.get("status") or "")
        txn_id = str(payload.get("provider_txn_id") or "")
        sig = str(payload.get("signature") or "")
        expected = self._sign(order_ref, status, txn_id)
        if not sig or not hmac.compare_digest(sig, expected):
            return VerificationResult(authentic=False, order_ref=order_ref, error_message="Invalid gateway signature")
        return VerificationResult(authentic=True, order_ref=order_ref, status=status, provider_txn_id=txn_id, raw=payload)

    async def handle_callback(self, payload: Dict[str, Any], headers: Dict[str, str]) -> VerificationResult:
        return await self.verify_payment(str(payload.get("order_ref") or ""), payload)
```

---

## 4. Unicode HarfBuzz PDF Font Helper (`services/pdf_fonts.py`)

Bundle `NotoSans-Regular.ttf`, `NotoSans-Bold.ttf`, `NotoSansDevanagari-Regular.ttf`, and `NotoSansDevanagari-Bold.ttf` in `backend/app/assets/fonts/` with `reportlab` + `uharfbuzz`:

```python
from datetime import datetime, timezone, timedelta
from pathlib import Path
import re
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

IST_TZ = timezone(timedelta(hours=5, minutes=30))
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F\uA8E0-\uA8FF]")
_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_REGISTERED = False


def ensure_pdf_fonts_registered() -> bool:
    global _REGISTERED
    if _REGISTERED:
        return True
    dev_reg = _FONTS_DIR / "NotoSansDevanagari-Regular.ttf"
    dev_bold = _FONTS_DIR / "NotoSansDevanagari-Bold.ttf"
    if not (dev_reg.exists() and dev_bold.exists()):
        return False
    # shapable=True activates uharfbuzz shaping for Indic conjuncts & matras
    pdfmetrics.registerFont(TTFont("NotoSansDevanagari", str(dev_reg), shapable=True))
    pdfmetrics.registerFont(TTFont("NotoSansDevanagari-Bold", str(dev_bold), shapable=True))
    _REGISTERED = True
    return True


def format_ist_datetime(dt: datetime | None, fallback: str = "Not recorded") -> str:
    if not dt:
        return fallback
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST_TZ).strftime("%d %b %Y, %I:%M %p IST")
```
