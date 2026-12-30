# Payment Starter Pack 1 — Core Models, `txnid`, Complete `EasebuzzGatewayAdapter` & `MockGatewayAdapter`, `pt_sync` & AES-256-GCM Vault

> **Back to Payments Master:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Fee & Split Core Code:** [../../kalpataru/templates/easebuzz-split-and-fee-engine-pack.md](../../kalpataru/templates/easebuzz-split-and-fee-engine-pack.md) • **Schemas, Services, Webhooks & Tests:** [backend-orchestration-schemas-webhooks-and-tests-pack.md](./backend-orchestration-schemas-webhooks-and-tests-pack.md) • **ERP Ledger & Tally Bridge:** [erp-ledger-waterfall-refunds-and-tally-pack.md](./erp-ledger-waterfall-refunds-and-tally-pack.md)

Complete verbatim backend primitives for `payment_engine/models.py`, `txnid.py`, `gateways/base.py`, `gateways/easebuzz.py` (full `httpx.AsyncClient` Initiate + Callback Verify + v2.1 Retrieve), `gateways/mock.py`, `pt_sync.py`, and `services/vault.py`.

---

## 1. Unified 5-Table Models + Runtime Mode `FinanceSettings` (`payment_engine/models.py`)

```python
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID as PyUUID, uuid4
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.payment_engine.types import paise_to_decimal


class FinanceSettings(Base):
    """Singleton (id=1) encrypted treasury bank vault + runtime Mock/Beta/Prod gateway mode."""
    __tablename__ = "finance_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_finance_settings_singleton"),
        CheckConstraint("gateway_fee_bps >= 0 AND gateway_fee_bps <= 1000", name="ck_finance_fee_bps"),
        CheckConstraint("gateway_gst_bps >= 0 AND gateway_gst_bps <= 5000", name="ck_finance_gst_bps"),
        CheckConstraint("payment_target_env IS NULL OR payment_target_env IN ('beta', 'production')", name="ck_finance_settings_payment_target_env"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    account_holder_name: Mapped[str] = mapped_column(String(140), nullable=False, default="")
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    branch_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    account_type: Mapped[str] = mapped_column(String(20), nullable=False, default="CURRENT")
    ifsc_code: Mapped[str] = mapped_column(String(11), nullable=False, default="")
    account_number_encrypted: Mapped[str] = mapped_column(Text, nullable=False, default="")
    account_number_last4: Mapped[str] = mapped_column(String(4), nullable=False, default="")
    upi_id_encrypted: Mapped[str] = mapped_column(Text, nullable=False, default="")
    upi_id_masked: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    easebuzz_merchant_label: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    settlement_cycle_note: Mapped[str] = mapped_column(String(120), nullable=False, default="T+2 Business Days (Online) / Instant (Direct)")
    gateway_fee_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    gateway_gst_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=1800)
    use_mock_payment: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=None)
    payment_target_env: Mapped[str | None] = mapped_column(String(20), nullable=True, default=None)
    updated_by_admin_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))


class SettlementAccount(Base):
    __tablename__ = "settlement_accounts"
    __table_args__ = (
        CheckConstraint("role IN ('ORGANIZER', 'PLATFORM_CONVENIENCE')", name="ck_settlement_accounts_role"),
        Index("ix_settlement_accounts_role_active", "role", "is_active"),
        Index("uq_settlement_accounts_singleton_platform", "role", unique=True,
              postgresql_where=text("role = 'PLATFORM_CONVENIENCE' AND is_active = true")),
        Index("uq_settlement_accounts_default_organizer", "role", unique=True,
              postgresql_where=text("role = 'ORGANIZER' AND is_default = true")),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="ORGANIZER")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    easebuzz_account_label: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    ifsc_code: Mapped[str] = mapped_column(String(11), nullable=False, default="", server_default="")
    account_number_encrypted: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    account_number_last4: Mapped[str] = mapped_column(String(4), nullable=False, default="", server_default="")
    notes: Mapped[str | None] = mapped_column(String(240), nullable=True)
    updated_by_admin_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))


class PaymentFeeConfig(Base):
    __tablename__ = "payment_fee_configs"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_payment_fee_configs_version_pos"),
        Index("uq_payment_fee_configs_active", "is_active", unique=True, postgresql_where=text("is_active = true")),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    config_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_by_admin_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"
    __table_args__ = (
        CheckConstraint("base_amount_paise > 0", name="ck_pay_tx_base_positive"),
        CheckConstraint("convenience_fee_paise >= 0", name="ck_pay_tx_conv_nonneg"),
        CheckConstraint("gst_on_fee_paise >= 0", name="ck_pay_tx_gst_nonneg"),
        CheckConstraint(
            "total_payable_paise = base_amount_paise + convenience_fee_paise + gst_on_fee_paise",
            name="ck_pay_tx_total_matches_parts",
        ),
        Index("ix_pay_tx_status", "status"),
        Index("ix_pay_tx_needs_reconciliation", "needs_reconciliation"),
        Index("uq_pay_tx_gateway_payment_id", "selected_gateway", "gateway_payment_id", unique=True,
              postgresql_where=text("gateway_payment_id IS NOT NULL")),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uuid: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), unique=True, nullable=False, default=uuid4, index=True)
    payer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    payer_mobile: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    payer_email: Mapped[str] = mapped_column(String(255), nullable=False)
    payer_flat_no: Mapped[str | None] = mapped_column(String(20), nullable=True)
    selected_gateway: Mapped[str] = mapped_column(String(24), nullable=False, default="MOCK")
    requested_payment_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="UPI")
    actual_payment_mode: Mapped[str | None] = mapped_column(String(24), nullable=True)
    payment_mode_mismatch: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR", server_default="INR")
    base_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    convenience_fee_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gst_on_fee_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_payable_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    fee_bearer: Mapped[str] = mapped_column(String(16), nullable=False, default="PAYER")
    fee_config_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    fee_config_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    fee_rule_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    split_breakdown_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    convenience_fee_refundable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    active_txnid: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True, index=True)
    gateway_order_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gateway_payment_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="QUOTED")
    receipt_no: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quote_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    needs_reconciliation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    reconciliation_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    draft_session_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    items = relationship("PaymentTransactionItem", back_populates="transaction", cascade="all, delete-orphan", order_by="PaymentTransactionItem.id.asc()")
    attempts = relationship("PaymentGatewayAttempt", back_populates="transaction", cascade="all, delete-orphan", order_by="PaymentGatewayAttempt.attempt_seq.asc()")

    @property
    def base_amount_decimal(self) -> Decimal: return paise_to_decimal(self.base_amount_paise)
    @property
    def convenience_fee_decimal(self) -> Decimal: return paise_to_decimal(self.convenience_fee_paise)
    @property
    def gst_on_fee_decimal(self) -> Decimal: return paise_to_decimal(self.gst_on_fee_paise)
    @property
    def total_payable_decimal(self) -> Decimal: return paise_to_decimal(self.total_payable_paise)


class PaymentTransactionItem(Base):
    __tablename__ = "payment_transaction_items"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_pay_tx_items_qty_pos"),
        CheckConstraint("unit_amount_paise > 0", name="ck_pay_tx_items_unit_pos"),
        CheckConstraint("line_total_paise = unit_amount_paise * quantity", name="ck_pay_tx_items_line"),
        CheckConstraint("refundable_amount_paise >= 0", name="ck_pay_tx_items_refund_nonneg"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[int] = mapped_column(Integer, ForeignKey("payment_transactions.id", ondelete="CASCADE"), nullable=False, index=True)
    item_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    item_slug: Mapped[str] = mapped_column(String(120), nullable=False)
    item_ref_id: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    participant_name: Mapped[str] = mapped_column(String(120), nullable=False)
    participant_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    refundable_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    settlement_account_id: Mapped[int] = mapped_column(Integer, ForeignKey("settlement_accounts.id", ondelete="RESTRICT"), nullable=False)
    linked_order_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    transaction = relationship("PaymentTransaction", back_populates="items")
    settlement_account = relationship("SettlementAccount")


class PaymentGatewayAttempt(Base):
    __tablename__ = "payment_gateway_attempts"
    __table_args__ = (
        CheckConstraint("attempt_seq >= 1", name="ck_pay_attempts_seq_pos"),
        CheckConstraint("total_payable_paise > 0", name="ck_pay_attempts_total_pos"),
        Index("uq_pay_attempts_gateway_payment_id", "gateway", "gateway_payment_id", unique=True,
              postgresql_where=text("gateway_payment_id IS NOT NULL")),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[int] = mapped_column(Integer, ForeignKey("payment_transactions.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    txnid: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    gateway: Mapped[str] = mapped_column(String(24), nullable=False)
    payment_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    base_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    convenience_fee_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gst_on_fee_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_payable_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    split_payload_json: Mapped[dict[str, Any] | list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    gateway_order_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gateway_access_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    gateway_payment_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(36), nullable=False, default="CREATED", index=True)
    actual_payment_mode: Mapped[str | None] = mapped_column(String(24), nullable=True)
    gateway_status_raw: Mapped[str | None] = mapped_column(String(64), nullable=True)
    gateway_error_message: Mapped[str | None] = mapped_column(String(300), nullable=True)
    callback_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    webhook_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    raw_gateway_meta: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    transaction = relationship("PaymentTransaction", back_populates="attempts")
```

---

## 2. Complete `payment_engine/txnid.py` (Unique <=40-Char CSPRNG `txnid`)

```python
from datetime import UTC, datetime
import hashlib, hmac, re, secrets
from app.payment_engine.types import TxnIdError

_PREFIX_CLEAN_RE = re.compile(r"[^A-Za-z0-9]+")
_BASE36_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_SAFE_TXNID_RE = re.compile(r"^[A-Za-z0-9_-]{8,40}$")
MAX_TXNID_LENGTH = 40

def _to_base36(number: int) -> str:
    if isinstance(number, bool) or not isinstance(number, int) or number < 0:
        raise TxnIdError("Record primary key for txnid must be a non-negative integer.")
    if number == 0:
        return "0"
    chars: list[str] = []
    n = number
    while n > 0:
        n, rem = divmod(n, 36)
        chars.append(_BASE36_ALPHABET[rem])
    return "".join(reversed(chars))

def sanitize_prefix(prefix: str) -> str:
    cleaned = _PREFIX_CLEAN_RE.sub("", (prefix or "").strip()).upper()
    if len(cleaned) < 2:
        raise TxnIdError("txnid prefix must contain at least 2 alphanumeric characters.")
    return cleaned[:10]

def validate_txnid(txnid: str) -> str:
    cleaned = (txnid or "").strip()
    if not _SAFE_TXNID_RE.fullmatch(cleaned):
        raise TxnIdError("Invalid txnid format: must be 8–40 characters (A-Z, a-z, 0-9, '_' or '-').")
    return cleaned

def generate_unique_txnid(
    *, prefix: str, record_id: int, attempt_seq: int = 1,
    now: datetime | None = None, hash_secret: str | None = None,
) -> str:
    clean_prefix = sanitize_prefix(prefix)
    if isinstance(attempt_seq, bool) or not isinstance(attempt_seq, int) or attempt_seq < 1:
        raise TxnIdError("attempt_seq must be a positive integer.")
    pk_b36, att_b36 = _to_base36(record_id), _to_base36(attempt_seq)
    ts = (now or datetime.now(UTC)).astimezone(UTC).strftime("%y%m%d")
    nonce_hex = secrets.token_hex(5).upper()  # 40 bits CSPRNG entropy per attempt
    if hash_secret:
        raw = f"{clean_prefix}|{record_id}|{attempt_seq}|{ts}|{nonce_hex}".encode("utf-8")
        digest = hmac.new(hash_secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()[:16].upper()
        candidate = f"{clean_prefix}{ts}{pk_b36}{digest}"
    else:
        candidate = f"{clean_prefix}{ts}{pk_b36}A{att_b36}{nonce_hex}"
    if len(candidate) > MAX_TXNID_LENGTH:
        candidate = f"{clean_prefix}{ts}{pk_b36}{nonce_hex}"[:MAX_TXNID_LENGTH]
    return validate_txnid(candidate)
```

---

## 3. Complete `gateways/base.py` & `gateways/easebuzz.py` (Full HTTP Adapter)

```python
# backend/app/payment_engine/gateways/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from app.payment_engine.split_engine import SplitPlan
from app.payment_engine.types import GatewayAttemptStatus, GatewayProvider, PaymentInstrumentMode

@dataclass(frozen=True, slots=True)
class GatewayInitiateRequest:
    txnid: str; transaction_uuid: str; amount: Decimal; currency: str
    product_info: str; payer_name: str; payer_email: str; payer_phone: str
    payment_mode: PaymentInstrumentMode; split_plan: SplitPlan; surl: str; furl: str
    enforce_mode_lock: bool = True
    udf1: str = ""; udf2: str = ""; udf3: str = ""; udf4: str = ""; udf5: str = ""

@dataclass(frozen=True, slots=True)
class GatewayInitiateResult:
    provider: GatewayProvider; txnid: str; checkout_flow: str
    checkout_url: str | None = None; access_key: str | None = None
    gateway_order_id: str | None = None; gateway_key_public: str | None = None
    split_payload_sent: dict[str, Any] | list[dict[str, Any]] | None = None
    gateway_meta: dict[str, Any] = field(default_factory=dict)

@dataclass(frozen=True, slots=True)
class GatewayCallbackResult:
    provider: GatewayProvider; txnid: str; gateway_payment_id: str | None
    amount: Decimal; currency: str; normalized_status: GatewayAttemptStatus; raw_status: str
    actual_payment_mode: PaymentInstrumentMode | None
    error_message: str | None = None; gateway_meta: dict[str, Any] = field(default_factory=dict)

@dataclass(frozen=True, slots=True)
class GatewayStatusResult:
    provider: GatewayProvider; txnid: str; gateway_payment_id: str | None
    amount: Decimal | None; normalized_status: GatewayAttemptStatus; raw_status: str
    actual_payment_mode: PaymentInstrumentMode | None = None
    error_message: str | None = None; gateway_meta: dict[str, Any] = field(default_factory=dict)

class PaymentGatewayAdapter(ABC):
    provider: GatewayProvider
    @abstractmethod
    async def initiate_payment(self, req: GatewayInitiateRequest) -> GatewayInitiateResult: ...
    @abstractmethod
    def verify_callback_payload(self, payload: dict[str, Any], *, raw_body: bytes | None = None, signature_header: str | None = None) -> GatewayCallbackResult: ...
    @abstractmethod
    async def retrieve_transaction_status(self, *, txnid: str, amount: Decimal, payer_email: str, payer_phone: str, gateway_order_id: str | None = None, gateway_payment_id: str | None = None) -> GatewayStatusResult: ...
```

```python
# backend/app/payment_engine/gateways/easebuzz.py — Complete Production Easebuzz Adapter
from decimal import Decimal
import hashlib, hmac, json, logging, re
from typing import Any
import httpx
from app.config import get_settings
from app.payment_engine.gateways.base import (
    GatewayCallbackResult, GatewayInitiateRequest, GatewayInitiateResult, GatewayStatusResult, PaymentGatewayAdapter,
)
from app.payment_engine.types import (
    GatewayAttemptStatus, GatewayIntegrationError, GatewayProvider, PaymentInstrumentMode,
    format_inr_decimal, quantize_inr, to_decimal,
)

logger = logging.getLogger(__name__)
_UNSAFE_HASH_CHARS_RE = re.compile(r"[|\r\n\x00-\x1f\x7f]+")
_MODE_TO_EASEBUZZ_SHOW_MODE = {
    PaymentInstrumentMode.UPI: "UPI", PaymentInstrumentMode.DEBIT_CARD: "DC",
    PaymentInstrumentMode.CREDIT_CARD: "CC", PaymentInstrumentMode.NETBANKING: "NB",
    PaymentInstrumentMode.WALLET: "MW",
}

def sanitize_easebuzz_field(value: str | None, *, max_len: int = 120) -> str:
    cleaned = _UNSAFE_HASH_CHARS_RE.sub(" ", (value or "").strip())
    return re.sub(r"\s+", " ", cleaned).strip()[:max_len]

def compute_easebuzz_initiate_hash(*, key: str, salt: str, txnid: str, amount_str: str, productinfo: str, firstname: str, email: str, udfs: tuple[str, ...] = ("",) * 10) -> str:
    padded = tuple((udfs[i] if i < len(udfs) else "") for i in range(10))
    return hashlib.sha512("|".join([key, txnid, amount_str, productinfo, firstname, email, *padded, salt]).encode("utf-8")).hexdigest().lower()

def compute_easebuzz_reverse_hash(*, key: str, salt: str, status: str, txnid: str, amount_str: str, productinfo: str, firstname: str, email: str, udfs: tuple[str, ...] = ("",) * 10, additional_charges: str = "") -> str:
    padded = tuple((udfs[i] if i < len(udfs) else "") for i in range(10))
    parts = [salt, status, *reversed(padded), email, firstname, productinfo, amount_str, txnid, key]
    if (cleaned_add := (additional_charges or "").strip()):
        parts = [cleaned_add, *parts]
    return hashlib.sha512("|".join(parts).encode("utf-8")).hexdigest().lower()

def verify_easebuzz_reverse_hash(payload: dict[str, Any], *, key: str, salt: str) -> bool:
    received = str(payload.get("hash") or "").strip().lower()
    if len(received) != 128:
        return False
    udfs = tuple(str(payload.get(f"udf{i}") or "") for i in range(1, 11))
    add = str(payload.get("additional_charges") or "").strip()
    common = dict(key=key, salt=salt, status=str(payload.get("status") or ""), txnid=str(payload.get("txnid") or ""), amount_str=str(payload.get("amount") or ""), productinfo=str(payload.get("productinfo") or ""), firstname=str(payload.get("firstname") or ""), email=str(payload.get("email") or ""), udfs=udfs)
    if hmac.compare_digest(compute_easebuzz_reverse_hash(**common, additional_charges=add), received):
        return True
    # Live Easebuzz quirk: sends additional_charges="0.00" while hashing without prepending it
    if add in {"0", "0.0", "0.00"}:
        return hmac.compare_digest(compute_easebuzz_reverse_hash(**common, additional_charges=""), received)
    return False

def compute_easebuzz_retrieve_hash(*, key: str, txnid: str, salt: str) -> str:
    return hashlib.sha512(f"{key}|{txnid}|{salt}".encode("utf-8")).hexdigest().lower()

def map_easebuzz_status(raw_status: str | None) -> GatewayAttemptStatus:
    s = (raw_status or "").strip().lower()
    if s == "success": return GatewayAttemptStatus.SUCCESS
    if s in ("usercancelled", "user_cancelled", "cancelled"): return GatewayAttemptStatus.USER_CANCELLED
    if s in ("pending", "initiated", "in_progress"): return GatewayAttemptStatus.PENDING
    if s in ("expired", "timeout"): return GatewayAttemptStatus.EXPIRED
    return GatewayAttemptStatus.FAILED

def normalize_easebuzz_actual_mode(raw_mode: str | None, card_type: str | None = None) -> PaymentInstrumentMode | None:
    mode, ctype = (raw_mode or "").strip().upper(), (card_type or "").strip().upper()
    if mode in ("UPI", "UPI_INTENT", "UPI_COLLECT", "QR"): return PaymentInstrumentMode.UPI
    if mode in ("DC", "DEBIT_CARD", "DEBIT CARD") or ctype in ("DEBIT", "DEBIT CARD", "DC"): return PaymentInstrumentMode.DEBIT_CARD
    if mode in ("CC", "CREDIT_CARD", "CREDIT CARD") or ctype in ("CREDIT", "CREDIT CARD", "CC"): return PaymentInstrumentMode.CREDIT_CARD
    if mode in ("NB", "NETBANKING", "NET BANKING"): return PaymentInstrumentMode.NETBANKING
    if mode in ("MW", "WALLET", "OLA", "PAYTM_WALLET"): return PaymentInstrumentMode.WALLET
    return None

def map_payment_mode_to_easebuzz_show_mode(mode: PaymentInstrumentMode) -> str | None:
    return _MODE_TO_EASEBUZZ_SHOW_MODE.get(mode)


class EasebuzzGatewayAdapter(PaymentGatewayAdapter):
    provider = GatewayProvider.EASEBUZZ

    async def initiate_payment(
        self, req: GatewayInitiateRequest, *, key: str | None = None, salt: str | None = None,
        initiate_url: str | None = None, checkout_base_url: str | None = None, easebuzz_env: str | None = None,
    ) -> GatewayInitiateResult:
        settings = get_settings()
        eff_key = (key or settings.effective_easebuzz_key).strip()
        eff_salt = (salt or settings.effective_easebuzz_salt).strip()
        eff_init_url = (initiate_url or settings.easebuzz_initiate_url).strip()
        eff_checkout_base = (checkout_base_url or settings.easebuzz_checkout_base_url).strip()
        eff_env = (easebuzz_env or settings.easebuzz_env).strip()

        amount_str = format_inr_decimal(req.amount)
        productinfo = sanitize_easebuzz_field(req.product_info, max_len=100) or "OnFees Payment"
        firstname = sanitize_easebuzz_field(req.payer_name, max_len=60) or "Payer"
        email = sanitize_easebuzz_field(req.payer_email, max_len=100)
        phone = re.sub(r"\D+", "", req.payer_phone)[-10:]
        udfs = (
            sanitize_easebuzz_field(req.udf1, max_len=100), sanitize_easebuzz_field(req.udf2, max_len=100),
            sanitize_easebuzz_field(req.udf3, max_len=100), sanitize_easebuzz_field(req.udf4, max_len=100),
            sanitize_easebuzz_field(req.udf5, max_len=100), "", "", "", "", "",
        )
        hash_val = compute_easebuzz_initiate_hash(
            key=eff_key, salt=eff_salt, txnid=req.txnid, amount_str=amount_str,
            productinfo=productinfo, firstname=firstname, email=email, udfs=udfs,
        )
        split_dict = req.split_plan.to_easebuzz_split_payments(require_labels=True) if settings.easebuzz_enable_splits else {}
        form_payload: dict[str, str] = {
            "key": eff_key, "txnid": req.txnid, "amount": amount_str, "productinfo": productinfo,
            "firstname": firstname, "email": email, "phone": phone, "surl": req.surl, "furl": req.furl,
            "hash": hash_val, **{f"udf{i+1}": udfs[i] for i in range(10)},
        }
        if split_dict:
            form_payload["split_payments"] = json.dumps(split_dict, separators=(",", ":"))
        if req.enforce_mode_lock and (show_mode := map_payment_mode_to_easebuzz_show_mode(req.payment_mode)):
            form_payload["show_payment_mode"] = show_mode

        try:
            async with httpx.AsyncClient(timeout=settings.easebuzz_timeout_seconds) as client:
                resp = await client.post(eff_init_url, data=form_payload, headers={"Accept": "application/json"})
        except httpx.TimeoutException as exc:
            raise GatewayIntegrationError("Payment gateway timed out while initiating payment.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise GatewayIntegrationError("Unable to reach Easebuzz payment gateway.", retryable=True) from exc

        try:
            body = resp.json()
        except ValueError as exc:
            raise GatewayIntegrationError(f"Easebuzz returned non-JSON response (HTTP {resp.status_code}).", retryable=resp.status_code >= 500) from exc

        if resp.status_code >= 500 or not isinstance(body, dict):
            raise GatewayIntegrationError("Easebuzz gateway is temporarily unavailable.", retryable=True)
        if int(body.get("status", 0)) != 1 or not body.get("data"):
            data_msg, desc_msg = str(body.get("data") or "").strip(), str(body.get("error_desc") or "").strip()
            err = f"{data_msg} ({desc_msg})" if (data_msg and desc_msg and data_msg.lower() != desc_msg.lower()) else (data_msg or desc_msg or "Gateway rejected request.")
            raise GatewayIntegrationError(f"Easebuzz initiation failed: {err}", retryable=False)

        access_key = str(body["data"]).strip()
        return GatewayInitiateResult(
            provider=self.provider, txnid=req.txnid, checkout_flow="redirect",
            checkout_url=f"{eff_checkout_base}/{access_key}", access_key=access_key,
            gateway_order_id=req.txnid, gateway_key_public=eff_key, split_payload_sent=split_dict,
            gateway_meta={"env": eff_env, "show_payment_mode": form_payload.get("show_payment_mode")},
        )

    def verify_callback_payload(self, payload: dict[str, Any], *, raw_body: bytes | None = None, signature_header: str | None = None, key: str | None = None, salt: str | None = None) -> GatewayCallbackResult:
        settings = get_settings()
        eff_key, eff_salt = (key or settings.effective_easebuzz_key).strip(), (salt or settings.effective_easebuzz_salt).strip()
        if not verify_easebuzz_reverse_hash(payload, key=eff_key, salt=eff_salt):
            raise GatewayIntegrationError("Invalid Easebuzz response hash signature.")
        txnid = str(payload.get("txnid") or "").strip()
        if not txnid:
            raise GatewayIntegrationError("Easebuzz callback missing txnid.")
        try:
            amount = quantize_inr(to_decimal(str(payload.get("amount") or "").strip()))
        except Exception as exc:
            raise GatewayIntegrationError("Invalid amount in Easebuzz callback.") from exc
        raw_status = str(payload.get("status") or "").strip()
        err_msg = str(payload.get("error_Message") or payload.get("error") or "").strip() or None
        if err_msg and err_msg.upper() == "NA":
            err_msg = None
        return GatewayCallbackResult(
            provider=self.provider, txnid=txnid,
            gateway_payment_id=str(payload.get("easepayid") or "").strip() or None,
            amount=amount, currency="INR", normalized_status=map_easebuzz_status(raw_status), raw_status=raw_status,
            actual_payment_mode=normalize_easebuzz_actual_mode(str(payload.get("mode") or ""), str(payload.get("card_type") or "")),
            error_message=err_msg,
            gateway_meta={
                "bank_ref_num": str(payload.get("bank_ref_num") or "").strip() or None,
                "bankcode": str(payload.get("bankcode") or "").strip() or None,
                "pg_type": str(payload.get("PG_TYPE") or "").strip() or None,
                "mode_raw": str(payload.get("mode") or "").strip() or None,
                "card_type_raw": str(payload.get("card_type") or "").strip() or None,
                "net_amount_debit": str(payload.get("net_amount_debit") or "").strip() or None,
            },
        )

    async def retrieve_transaction_status(self, *, txnid: str, amount: Decimal, payer_email: str, payer_phone: str, gateway_order_id: str | None = None, gateway_payment_id: str | None = None, key: str | None = None, salt: str | None = None, retrieve_url: str | None = None) -> GatewayStatusResult:
        settings = get_settings()
        eff_key = (key or settings.effective_easebuzz_key).strip()
        eff_salt = (salt or settings.effective_easebuzz_salt).strip()
        target_url = (retrieve_url or settings.easebuzz_retrieve_url).strip()
        form_data = {"key": eff_key, "txnid": txnid, "hash": compute_easebuzz_retrieve_hash(key=eff_key, txnid=txnid, salt=eff_salt)}
        try:
            async with httpx.AsyncClient(timeout=settings.easebuzz_timeout_seconds) as client:
                resp = await client.post(target_url, data=form_data, headers={"Accept": "application/json"})
        except httpx.TimeoutException as exc:
            raise GatewayIntegrationError("Timed out verifying transaction with Easebuzz Retrieve API.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise GatewayIntegrationError("Network error verifying transaction with Easebuzz Retrieve API.", retryable=True) from exc
        try:
            body = resp.json()
        except ValueError as exc:
            raise GatewayIntegrationError(f"Invalid JSON from Easebuzz Retrieve API (HTTP {resp.status_code}).", retryable=True) from exc

        if not isinstance(body, dict) or not body.get("status"):
            return GatewayStatusResult(
                provider=self.provider, txnid=txnid, gateway_payment_id=gateway_payment_id, amount=None,
                normalized_status=GatewayAttemptStatus.PENDING, raw_status="not_found_or_pending",
                error_message=str(body.get("msg") if isinstance(body, dict) else "Retrieve API returned false"),
            )
        msg_data = body.get("msg")
        record = msg_data[0] if isinstance(msg_data, list) and msg_data else (msg_data if isinstance(msg_data, dict) else {})
        raw_status = str(record.get("status") or "").strip()
        raw_amt = record.get("amount")
        return GatewayStatusResult(
            provider=self.provider, txnid=txnid,
            gateway_payment_id=str(record.get("easepayid") or "").strip() or gateway_payment_id,
            amount=quantize_inr(to_decimal(str(raw_amt))) if raw_amt is not None else None,
            normalized_status=map_easebuzz_status(raw_status), raw_status=raw_status or "unknown",
            actual_payment_mode=normalize_easebuzz_actual_mode(str(record.get("mode") or ""), str(record.get("card_type") or "")),
            error_message=str(record.get("error_Message") or "").strip() or None,
            gateway_meta={"bank_ref_num": str(record.get("bank_ref_num") or "").strip() or None, "mode_raw": str(record.get("mode") or "").strip() or None},
        )
```

---

## 4. Complete `gateways/mock.py` (Easebuzz-Identical SHA-512 Local Simulator)

```python
from decimal import Decimal
import secrets
from typing import Any
from app.config import get_settings
from app.payment_engine.gateways.base import (
    GatewayCallbackResult, GatewayInitiateRequest, GatewayInitiateResult, GatewayStatusResult, PaymentGatewayAdapter,
)
from app.payment_engine.gateways.easebuzz import (
    compute_easebuzz_initiate_hash, compute_easebuzz_reverse_hash, map_easebuzz_status,
    map_payment_mode_to_easebuzz_show_mode, normalize_easebuzz_actual_mode, sanitize_easebuzz_field, verify_easebuzz_reverse_hash,
)
from app.payment_engine.types import GatewayAttemptStatus, GatewayIntegrationError, GatewayProvider, PaymentInstrumentMode, format_inr_decimal, quantize_inr, to_decimal

def build_signed_mock_easebuzz_callback(
    *, txnid: str, amount: Decimal, productinfo: str, firstname: str, email: str,
    status: str = "success", actual_mode: PaymentInstrumentMode = PaymentInstrumentMode.UPI,
    udf1: str = "", udf2: str = "", udf3: str = "", udf4: str = "", udf5: str = "",
    easepayid: str | None = None, error_message: str | None = None,
) -> dict[str, str]:
    settings = get_settings()
    key, salt = settings.effective_easebuzz_key, settings.effective_easebuzz_salt
    amount_str = format_inr_decimal(amount)
    clean_prod, clean_first, clean_email = sanitize_easebuzz_field(productinfo, max_len=100) or "Event", sanitize_easebuzz_field(firstname, max_len=60) or "Payer", sanitize_easebuzz_field(email, max_len=100)
    udfs = (sanitize_easebuzz_field(udf1, max_len=100), sanitize_easebuzz_field(udf2, max_len=100), sanitize_easebuzz_field(udf3, max_len=100), sanitize_easebuzz_field(udf4, max_len=100), sanitize_easebuzz_field(udf5, max_len=100), "", "", "", "", "")
    rev_hash = compute_easebuzz_reverse_hash(key=key, salt=salt, status=status, txnid=txnid, amount_str=amount_str, productinfo=clean_prod, firstname=clean_first, email=clean_email, udfs=udfs)
    return {
        "key": key, "txnid": txnid, "amount": amount_str, "productinfo": clean_prod, "firstname": clean_first, "email": clean_email,
        "status": status, "easepayid": easepayid or f"EBPAY_MOCK_{secrets.token_hex(6).upper()}",
        "mode": map_payment_mode_to_easebuzz_show_mode(actual_mode) or "UPI",
        "card_type": "Credit Card" if actual_mode == PaymentInstrumentMode.CREDIT_CARD else ("Debit Card" if actual_mode == PaymentInstrumentMode.DEBIT_CARD else "NA"),
        "bank_ref_num": f"MOCKUTR{secrets.token_hex(5).upper()}",
        "error_Message": error_message or ("NA" if status == "success" else "Mock payment failure"),
        **{f"udf{i+1}": udfs[i] for i in range(10)}, "hash": rev_hash,
    }


class MockGatewayAdapter(PaymentGatewayAdapter):
    provider = GatewayProvider.MOCK

    async def initiate_payment(self, req: GatewayInitiateRequest) -> GatewayInitiateResult:
        settings = get_settings()
        key, salt = settings.effective_easebuzz_key, settings.effective_easebuzz_salt
        udfs = (sanitize_easebuzz_field(req.udf1), sanitize_easebuzz_field(req.udf2), sanitize_easebuzz_field(req.udf3), sanitize_easebuzz_field(req.udf4), sanitize_easebuzz_field(req.udf5), "", "", "", "", "")
        fwd = compute_easebuzz_initiate_hash(key=key, salt=salt, txnid=req.txnid, amount_str=format_inr_decimal(req.amount), productinfo=sanitize_easebuzz_field(req.product_info, max_len=100) or "Event", firstname=sanitize_easebuzz_field(req.payer_name, max_len=60) or "Payer", email=sanitize_easebuzz_field(req.payer_email, max_len=100), udfs=udfs)
        split_dict = req.split_plan.to_easebuzz_split_payments(require_labels=False)
        access_key = f"mock_ak_{secrets.token_hex(12)}"
        base = settings.public_base_url.rstrip("/")
        return GatewayInitiateResult(
            provider=self.provider, txnid=req.txnid, checkout_flow="mock_redirect",
            checkout_url=f"{base}/checkout/mock-gateway?txnid={req.txnid}&tx={req.transaction_uuid}&access_key={access_key}",
            access_key=access_key, gateway_order_id=f"mock_ord_{req.txnid}", gateway_key_public=key,
            split_payload_sent=split_dict, gateway_meta={"simulated_easebuzz_hash_prefix": fwd[:16], "show_payment_mode": map_payment_mode_to_easebuzz_show_mode(req.payment_mode) if req.enforce_mode_lock else None},
        )

    def verify_callback_payload(self, payload: dict[str, Any], *, raw_body: bytes | None = None, signature_header: str | None = None) -> GatewayCallbackResult:
        settings = get_settings()
        if not verify_easebuzz_reverse_hash(payload, key=settings.effective_easebuzz_key, salt=settings.effective_easebuzz_salt):
            raise GatewayIntegrationError("Invalid mock gateway response hash signature.")
        txnid = str(payload.get("txnid") or "").strip()
        if not txnid:
            raise GatewayIntegrationError("Callback payload missing txnid.")
        raw_status = str(payload.get("status") or "").strip()
        err = str(payload.get("error_Message") or "").strip() or None
        return GatewayCallbackResult(
            provider=self.provider, txnid=txnid, gateway_payment_id=str(payload.get("easepayid") or "").strip() or None,
            amount=quantize_inr(to_decimal(str(payload.get("amount") or "").strip())), currency="INR",
            normalized_status=map_easebuzz_status(raw_status), raw_status=raw_status,
            actual_payment_mode=normalize_easebuzz_actual_mode(str(payload.get("mode") or ""), str(payload.get("card_type") or "")),
            error_message=None if (err and err.upper() == "NA") else err,
            gateway_meta={"bank_ref_num": str(payload.get("bank_ref_num") or "").strip() or None},
        )

    async def retrieve_transaction_status(self, *, txnid: str, amount: Decimal, payer_email: str, payer_phone: str, gateway_order_id: str | None = None, gateway_payment_id: str | None = None) -> GatewayStatusResult:
        return GatewayStatusResult(provider=self.provider, txnid=txnid, gateway_payment_id=gateway_payment_id, amount=amount, normalized_status=GatewayAttemptStatus.PENDING, raw_status="mock_pending", gateway_meta={"mock_retrieve": True})
```

---

## 5. Complete `payment_engine/pt_sync.py` (Single-Order → Unified PT Sub-Order Mirror)

```python
from datetime import UTC, datetime, timedelta
from typing import Any
import uuid
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.payment_engine.models import PaymentGatewayAttempt, PaymentTransaction, PaymentTransactionItem
from app.payment_engine.types import GatewayAttemptStatus, TransactionStatus

def _append_note(existing: str | None, note: str) -> str:
    return note[:300] if not existing else f"{existing} | {note}"[:300]

async def upsert_pt_and_sub_order_for_single_order(
    db: AsyncSession, *, linked_order_id: int, item_kind: str, item_slug: str, item_ref_id: int,
    title: str, participant_name: str, payer_name: str, payer_mobile: str, payer_email: str,
    gateway: str, payment_mode: str, txnid: str, access_key: str,
    base_amount_paise: int, convenience_fee_paise: int, gst_on_fee_paise: int, total_payable_paise: int,
    settlement_account_id: int, fee_config_version: int, fee_config_hash: str,
    fee_rule_snapshot: dict[str, Any], split_breakdown_json: list[dict[str, Any]],
    split_payload_sent: dict[str, float] | None = None, quote_ttl_minutes: int = 15,
) -> tuple[PaymentTransaction, PaymentGatewayAttempt]:
    now = datetime.now(UTC)
    existing_item = (await db.execute(select(PaymentTransactionItem).where(PaymentTransactionItem.linked_order_id == linked_order_id).limit(1))).scalar_one_or_none()
    tx: PaymentTransaction | None = None
    if existing_item is not None:
        tx = (await db.execute(select(PaymentTransaction).options(selectinload(PaymentTransaction.attempts)).where(PaymentTransaction.id == existing_item.transaction_id).with_for_update())).scalar_one_or_none()

    if tx is not None and tx.status != TransactionStatus.SUCCESS.value:
        await db.execute(
            update(PaymentGatewayAttempt)
            .where(PaymentGatewayAttempt.transaction_id == tx.id, PaymentGatewayAttempt.status.in_(["CREATED", "INITIATED", "PENDING"]))
            .values(status=GatewayAttemptStatus.SUPERSEDED.value, updated_at=now)
        )
        tx.selected_gateway, tx.requested_payment_mode = gateway, payment_mode
        tx.base_amount_paise, tx.convenience_fee_paise, tx.gst_on_fee_paise, tx.total_payable_paise = base_amount_paise, convenience_fee_paise, gst_on_fee_paise, total_payable_paise
        tx.fee_config_version, tx.fee_config_hash, tx.fee_rule_snapshot, tx.split_breakdown_json = fee_config_version, fee_config_hash, fee_rule_snapshot, split_breakdown_json
        tx.active_txnid, tx.gateway_order_id, tx.status = txnid, txnid, TransactionStatus.INITIATED.value
        tx.quote_expires_at, tx.updated_at = now + timedelta(minutes=quote_ttl_minutes), now
        existing_item.unit_amount_paise = existing_item.line_total_paise = existing_item.refundable_amount_paise = base_amount_paise
        existing_item.settlement_account_id = settlement_account_id
        next_seq = max((a.attempt_seq for a in tx.attempts), default=0) + 1
    else:
        tx = PaymentTransaction(
            uuid=uuid.uuid4(), payer_name=payer_name, payer_mobile=payer_mobile, payer_email=payer_email,
            selected_gateway=gateway, requested_payment_mode=payment_mode, currency="INR",
            base_amount_paise=base_amount_paise, convenience_fee_paise=convenience_fee_paise,
            gst_on_fee_paise=gst_on_fee_paise, total_payable_paise=total_payable_paise,
            fee_config_version=fee_config_version, fee_config_hash=fee_config_hash,
            fee_rule_snapshot=fee_rule_snapshot, split_breakdown_json=split_breakdown_json,
            active_txnid=txnid, gateway_order_id=txnid, status=TransactionStatus.INITIATED.value,
            quote_expires_at=now + timedelta(minutes=quote_ttl_minutes), created_at=now, updated_at=now,
        )
        db.add(tx)
        await db.flush()
        db.add(PaymentTransactionItem(
            transaction_id=tx.id, item_kind=item_kind, item_slug=item_slug, item_ref_id=item_ref_id,
            title=title[:160], participant_name=participant_name[:120], quantity=1,
            unit_amount_paise=base_amount_paise, line_total_paise=base_amount_paise,
            refundable_amount_paise=base_amount_paise, settlement_account_id=settlement_account_id,
            linked_order_id=linked_order_id,
        ))
        next_seq = 1

    attempt = PaymentGatewayAttempt(
        transaction_id=tx.id, attempt_seq=next_seq, txnid=txnid, gateway=gateway, payment_mode=payment_mode,
        base_amount_paise=base_amount_paise, convenience_fee_paise=convenience_fee_paise,
        gst_on_fee_paise=gst_on_fee_paise, total_payable_paise=total_payable_paise,
        split_payload_json=split_payload_sent, gateway_order_id=txnid, gateway_access_key=access_key,
        status=GatewayAttemptStatus.INITIATED.value, created_at=now, updated_at=now,
    )
    db.add(attempt)
    await db.flush()
    return tx, attempt

async def sync_pt_on_single_order_confirmed(db: AsyncSession, *, txnid: str, easepayid: str, receipt_no: int | None, actual_mode: str | None, gateway_status_raw: str | None, source: str) -> PaymentTransaction | None:
    attempt = (await db.execute(select(PaymentGatewayAttempt).where(PaymentGatewayAttempt.txnid == txnid).with_for_update())).scalar_one_or_none()
    if attempt is None: return None
    tx = (await db.execute(select(PaymentTransaction).where(PaymentTransaction.id == attempt.transaction_id).with_for_update())).scalar_one()
    now = datetime.now(UTC)
    if source == "callback": attempt.callback_received_at = now
    elif source == "webhook": attempt.webhook_received_at = now
    attempt.last_verified_at, attempt.gateway_status_raw = now, (gateway_status_raw or "success")[:64]
    if actual_mode: attempt.actual_payment_mode = actual_mode

    if tx.status == TransactionStatus.SUCCESS.value:
        if (tx.gateway_payment_id and tx.gateway_payment_id == easepayid) or tx.active_txnid == attempt.txnid:
            attempt.status, attempt.gateway_payment_id = GatewayAttemptStatus.SUCCESS.value, easepayid
            return tx
        attempt.status, attempt.gateway_payment_id = GatewayAttemptStatus.DUPLICATE_PAID_NEEDS_REFUND.value, easepayid
        tx.needs_reconciliation = True
        tx.reconciliation_note = _append_note(tx.reconciliation_note, f"Duplicate capture {easepayid} on superseded txnid {attempt.txnid} (paid via {tx.active_txnid}/{tx.gateway_payment_id}); refund required.")
        tx.updated_at = now
        return tx

    mode_mismatch = bool(actual_mode and actual_mode != attempt.payment_mode)
    attempt.status, attempt.gateway_payment_id = GatewayAttemptStatus.SUCCESS.value, easepayid
    tx.active_txnid, tx.requested_payment_mode, tx.actual_payment_mode = attempt.txnid, attempt.payment_mode, (actual_mode or attempt.payment_mode)
    tx.payment_mode_mismatch = mode_mismatch
    tx.base_amount_paise, tx.convenience_fee_paise, tx.gst_on_fee_paise, tx.total_payable_paise = attempt.base_amount_paise, attempt.convenience_fee_paise, attempt.gst_on_fee_paise, attempt.total_payable_paise
    tx.gateway_payment_id, tx.status, tx.paid_at = easepayid, TransactionStatus.SUCCESS.value, now
    if receipt_no is not None: tx.receipt_no = receipt_no
    if mode_mismatch:
        tx.needs_reconciliation = True
        tx.reconciliation_note = _append_note(tx.reconciliation_note, f"Mode mismatch: quoted {attempt.payment_mode}, paid via {actual_mode}.")
    tx.updated_at = now
    return tx

async def sync_pt_on_single_order_status(db: AsyncSession, *, txnid: str, normalized_status: GatewayAttemptStatus, gateway_status_raw: str | None, error_message: str | None, source: str) -> PaymentTransaction | None:
    attempt = (await db.execute(select(PaymentGatewayAttempt).where(PaymentGatewayAttempt.txnid == txnid).with_for_update())).scalar_one_or_none()
    if attempt is None: return None
    tx = (await db.execute(select(PaymentTransaction).where(PaymentTransaction.id == attempt.transaction_id).with_for_update())).scalar_one()
    now = datetime.now(UTC)
    if attempt.status not in (GatewayAttemptStatus.SUCCESS.value, GatewayAttemptStatus.DUPLICATE_PAID_NEEDS_REFUND.value):
        attempt.status = normalized_status.value
    attempt.gateway_status_raw = (gateway_status_raw or normalized_status.value.lower())[:64]
    if error_message: attempt.gateway_error_message = error_message[:300]
    attempt.last_verified_at = attempt.updated_at = now
    if tx.status != TransactionStatus.SUCCESS.value and tx.active_txnid == attempt.txnid:
        tx.status, tx.updated_at = normalized_status.value, now
    return tx
```

---

## 6. Complete `services/vault.py` (HKDF-SHA256 + AES-256-GCM Bank Vault & Paise Fee Math)

```python
import base64, os
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from app.config import get_settings

_VAULT_VERSION_PREFIX = "v1:"
_VAULT_SALT = b"onfees-bank-vault-salt-v1"
_VAULT_INFO = b"onfees-bank-vault-aes256gcm-key-v1"
_VAULT_AAD = b"onfees:finance_settings:v1"

def _derive_vault_key() -> bytes:
    settings = get_settings()
    raw_secret = (settings.bank_vault_encryption_key or "").strip() or settings.jwt_secret
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=_VAULT_SALT, info=_VAULT_INFO).derive(raw_secret.encode("utf-8"))

def encrypt_vault_secret(plaintext: str) -> str:
    cleaned = plaintext.strip()
    if not cleaned: return ""
    nonce = os.urandom(12)
    ciphertext = AESGCM(_derive_vault_key()).encrypt(nonce, cleaned.encode("utf-8"), _VAULT_AAD)
    return f"{_VAULT_VERSION_PREFIX}{base64.urlsafe_b64encode(nonce + ciphertext).decode('ascii')}"

def decrypt_vault_secret(token: str) -> str:
    cleaned = (token or "").strip()
    if not cleaned: return ""
    if not cleaned.startswith(_VAULT_VERSION_PREFIX): raise ValueError("Unsupported bank vault format.")
    raw = base64.urlsafe_b64decode(cleaned[len(_VAULT_VERSION_PREFIX):].encode("ascii"))
    if len(raw) < 29: raise ValueError("Corrupted bank vault ciphertext.")
    try:
        return AESGCM(_derive_vault_key()).decrypt(raw[:12], raw[12:], _VAULT_AAD).decode("utf-8")
    except InvalidTag as exc:
        raise ValueError("Failed to authenticate bank vault ciphertext.") from exc

def mask_account_number(account_number: str) -> tuple[str, str]:
    digits = account_number.strip()
    if not digits: return "", ""
    last4 = digits[-4:]
    return ("•" * max(4, len(digits) - 4)) + last4, last4

def format_masked_account_from_last4(last4: str) -> str:
    return f"••••••••{last4.strip()}" if (last4 or "").strip() else ""

def mask_upi_id(upi_id: str) -> str:
    cleaned = upi_id.strip()
    if not cleaned or "@" not in cleaned: return ""
    local, handle = cleaned.split("@", 1)
    return f"{local[:2] if len(local) >= 2 else local[:1]}••••@{handle}"

def compute_gateway_fee_paise(fee_paise: int, gateway_fee_bps: int, gateway_gst_bps: int) -> tuple[int, int]:
    if fee_paise <= 0 or gateway_fee_bps <= 0:
        return 0, max(0, fee_paise)
    base_fee = (fee_paise * gateway_fee_bps + 5000) // 10000
    gst = (base_fee * gateway_gst_bps + 5000) // 10000
    total_fee = min(fee_paise, base_fee + gst)
    return total_fee, fee_paise - total_fee
```
