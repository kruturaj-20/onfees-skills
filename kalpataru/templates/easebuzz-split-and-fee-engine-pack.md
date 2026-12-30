# Template Pack 2 — Convenience-Fee (`18%` GST), Option 4-B Splits, Runtime Switcher (`0019`), `pt_sync`, Dedicated `surl`/`furl` & Easebuzz Gateway

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Reference:** [Ref 02 — Unified Payment Engine](../references/02-unified-payment-engine-easebuzz-splits-and-gst.md) • **Full Cross-Track Payments Kit:** [../../payments/BLUEPRINT.md](../../payments/BLUEPRINT.md)

Drop-in, exact-`Decimal`, zero-`float` implementation of Kalpataru's live payment engine (`0020` parity): Beta/Prod credential isolation + runtime Mock/Beta/Prod resolver (`0019`), versioned `FLAT`/`PERCENTAGE`/`SLAB` + `18%` GST fee calculator (`UPI ₹5`, `NB ₹15`, `DC/CC 1.5%`), Option 4-B multi-organizer + fixed platform split validator (with `allocate_percentage_splits`), CSPRNG `txnid` generator, Easebuzz SHA-512 adapter (`additional_charges="0.00"` quirk + `show_payment_mode` + `v2.1/retrieve`), `pt_sync.py` sub-order mirror, dedicated `surl`/`furl` router, and host-allowlisted frontend redirect helper.

---

## 1. Runtime Mock / Beta / Production Switcher & Beta/Prod Key Isolation (`config.py` + `0019`)

```python
# backend/alembic/versions/20260118_0019_finance_payment_runtime_mode.py (excerpt)
from alembic import op
import sqlalchemy as sa

def upgrade() -> None:
    op.add_column("finance_settings", sa.Column("use_mock_payment", sa.Boolean(), nullable=True))
    op.add_column("finance_settings", sa.Column("payment_target_env", sa.String(length=20), nullable=True))
    op.create_check_constraint(
        "ck_finance_settings_payment_target_env",
        "finance_settings",
        "payment_target_env IS NULL OR payment_target_env IN ('beta', 'production')",
    )
```

```python
# Key-isolation methods on Pydantic Settings (config.py) & runtime resolver (services/payments.py)
from dataclasses import dataclass
from typing import Literal

@dataclass(frozen=True, slots=True)
class ResolvedPaymentRuntime:
    use_mock_payment: bool
    payment_target_env: Literal["beta", "production"]
    effective_payment_type: Literal["mock", "beta", "production"]
    payment_mode: Literal["mock", "live"]
    easebuzz_env: Literal["test", "prod"]
    easebuzz_key: str
    easebuzz_salt: str
    initiate_url: str
    checkout_base_url: str
    retrieve_url: str
    beta_credentials_configured: bool
    prod_credentials_configured: bool


def get_easebuzz_credentials(settings, target_env: Literal["beta", "production"]) -> tuple[str, str]:
    """Strictly isolate Beta and Production Easebuzz keys so test credentials never bleed into prod."""
    if target_env == "production":
        fb_key = settings.easebuzz_key if settings.easebuzz_env == "prod" else ""
        fb_salt = settings.easebuzz_salt if settings.easebuzz_env == "prod" else ""
        return (settings.easebuzz_prod_key or fb_key).strip(), (settings.easebuzz_prod_salt or fb_salt).strip()
    fb_key = settings.easebuzz_key if settings.easebuzz_env == "test" else ""
    fb_salt = settings.easebuzz_salt if settings.easebuzz_env == "test" else ""
    return (settings.easebuzz_beta_key or fb_key).strip(), (settings.easebuzz_beta_salt or fb_salt).strip()


def resolve_payment_runtime_from_settings(settings, fs=None) -> ResolvedPaymentRuntime:
    use_mock = fs.use_mock_payment if (fs is not None and isinstance(fs.use_mock_payment, bool)) else settings.default_use_mock_payment
    raw_target = fs.payment_target_env.strip().lower() if (fs is not None and isinstance(fs.payment_target_env, str)) else ""
    target_env: Literal["beta", "production"] = (
        "production" if raw_target == "production" else ("beta" if raw_target == "beta" else settings.default_payment_target_env)
    )
    if settings.is_production:
        use_mock = False
        target_env = "production"  # Hard lock: Mock/Beta forbidden when APP_ENV=production

    beta_ok = settings.has_easebuzz_credentials("beta")
    prod_ok = settings.has_easebuzz_credentials("production")
    if use_mock:
        return ResolvedPaymentRuntime(
            use_mock_payment=True, payment_target_env=target_env, effective_payment_type="mock",
            payment_mode="mock", easebuzz_env="test" if target_env == "beta" else "prod",
            easebuzz_key="MOCK_EASEBUZZ_KEY", easebuzz_salt=settings.mock_payment_secret,
            initiate_url="https://testpay.easebuzz.in/payment/initiateLink",
            checkout_base_url="https://testpay.easebuzz.in/pay",
            retrieve_url="https://testdashboard.easebuzz.in/transaction/v2.1/retrieve",
            beta_credentials_configured=beta_ok, prod_credentials_configured=prod_ok,
        )

    eb_key, eb_salt = settings.get_easebuzz_credentials(target_env)
    is_prod = target_env == "production"
    return ResolvedPaymentRuntime(
        use_mock_payment=False, payment_target_env=target_env, effective_payment_type=target_env,
        payment_mode="live", easebuzz_env="prod" if is_prod else "test",
        easebuzz_key=eb_key, easebuzz_salt=eb_salt,
        initiate_url="https://pay.easebuzz.in/payment/initiateLink" if is_prod else "https://testpay.easebuzz.in/payment/initiateLink",
        checkout_base_url="https://pay.easebuzz.in/pay" if is_prod else "https://testpay.easebuzz.in/pay",
        retrieve_url="https://dashboard.easebuzz.in/transaction/v2.1/retrieve" if is_prod else "https://testdashboard.easebuzz.in/transaction/v2.1/retrieve",
        beta_credentials_configured=beta_ok, prod_credentials_configured=prod_ok,
    )
```

---

## 2. `payment_engine/types.py` & `payment_engine/fee_engine.py` (Exact `Decimal` + Live `18%` GST Defaults)

```python
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from enum import StrEnum
import hashlib, json
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TWO_PLACES, HUNDRED, ZERO = Decimal("0.01"), Decimal("100"), Decimal("0.00")

class GatewayProvider(StrEnum):
    EASEBUZZ = "EASEBUZZ"
    MOCK = "MOCK"

class PaymentInstrumentMode(StrEnum):
    UPI = "UPI"
    DEBIT_CARD = "DEBIT_CARD"
    CREDIT_CARD = "CREDIT_CARD"
    NETBANKING = "NETBANKING"
    WALLET = "WALLET"
    DEFAULT = "DEFAULT"

SELECTABLE_PAYMENT_MODES: tuple[str, ...] = ("UPI", "NETBANKING", "DEBIT_CARD", "CREDIT_CARD")

class FeeRuleType(StrEnum):
    FLAT = "FLAT"
    PERCENTAGE = "PERCENTAGE"
    SLAB = "SLAB"

class FeeBearer(StrEnum):
    PAYER = "PAYER"
    MERCHANT = "MERCHANT"

class SettlementPartyRole(StrEnum):
    ORGANIZER = "ORGANIZER"
    PLATFORM_CONVENIENCE = "PLATFORM_CONVENIENCE"

class GatewayAttemptStatus(StrEnum):
    CREATED = "CREATED"
    INITIATED = "INITIATED"
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    USER_CANCELLED = "USER_CANCELLED"
    SUPERSEDED = "SUPERSEDED"
    EXPIRED = "EXPIRED"
    DUPLICATE_PAID_NEEDS_REFUND = "DUPLICATE_PAID_NEEDS_REFUND"

class PaymentEngineError(Exception): ...
class FeeCalculationError(PaymentEngineError): ...
class SplitValidationError(PaymentEngineError): ...
class TxnIdError(PaymentEngineError): ...
class GatewayIntegrationError(PaymentEngineError):
    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable

def to_decimal(value: Decimal | int | str) -> Decimal:
    if isinstance(value, (bool, float)):
        raise FeeCalculationError("Float/bool forbidden for money; pass Decimal, int, or string.")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise FeeCalculationError("Monetary Decimal must be finite.")
        return value
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise FeeCalculationError(f"Invalid decimal: {value!r}") from exc
    if not dec.is_finite():
        raise FeeCalculationError("Monetary Decimal must be finite.")
    return dec

def quantize_inr(amount: Decimal) -> Decimal:
    return to_decimal(amount).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

def paise_to_decimal(paise: int) -> Decimal:
    if isinstance(paise, bool) or not isinstance(paise, int):
        raise FeeCalculationError("Paise must be an integer.")
    return (Decimal(paise) / HUNDRED).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

def decimal_to_paise(amount: Decimal) -> int:
    dec = to_decimal(amount)
    q = quantize_inr(dec)
    if dec != q:
        raise FeeCalculationError(f"Amount {dec} has >2 decimal places.")
    return int((q * HUNDRED).to_integral_exact())

def format_inr_decimal(amount: Decimal) -> str:
    return f"{quantize_inr(amount):.2f}"

DEFAULT_FEE_CONFIG_DICT: dict[str, Any] = {
    "fee_bearer": "PAYER",
    "gst_percent": "18.00",
    "convenience_fee_refundable": False,
    "modes": {
        "UPI": {"type": "FLAT", "label": "UPI (₹5 + 18% GST)", "flat_amount": "5.00", "percent": "0.00", "min_fee": "0.00", "max_fee": None, "slabs": []},
        "NETBANKING": {"type": "FLAT", "label": "NetBanking (₹15 + 18% GST)", "flat_amount": "15.00", "percent": "0.00", "min_fee": "0.00", "max_fee": None, "slabs": []},
        "DEBIT_CARD": {"type": "PERCENTAGE", "label": "Debit Card (1.5% + 18% GST)", "flat_amount": "0.00", "percent": "1.50", "min_fee": "0.00", "max_fee": None, "slabs": []},
        "CREDIT_CARD": {"type": "PERCENTAGE", "label": "Credit Card (1.5% + 18% GST)", "flat_amount": "0.00", "percent": "1.50", "min_fee": "0.00", "max_fee": None, "slabs": []},
        "WALLET": {"type": "PERCENTAGE", "label": "Wallet (1.5% + 18% GST)", "flat_amount": "0.00", "percent": "1.50", "min_fee": "0.00", "max_fee": None, "slabs": []},
        "DEFAULT": {"type": "PERCENTAGE", "label": "Standard Online Payment (1.5% + 18% GST)", "flat_amount": "0.00", "percent": "1.50", "min_fee": "0.00", "max_fee": None, "slabs": []},
    },
}

class FeeSlabTier(BaseModel):
    model_config = ConfigDict(extra="forbid")
    up_to: Decimal | None = None
    type: Literal["FLAT", "PERCENTAGE"] = "PERCENTAGE"
    flat_amount: Decimal = Decimal("0.00")
    percent: Decimal = Decimal("0.00")
    min_fee: Decimal = Decimal("0.00")
    max_fee: Decimal | None = None

    @field_validator("up_to", "flat_amount", "percent", "min_fee", "max_fee", mode="before")
    @classmethod
    def _coerce(cls, v: Any) -> Decimal | None:
        return None if (v is None or v == "") else to_decimal(v)

class ModeFeeRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: FeeRuleType = FeeRuleType.PERCENTAGE
    label: str = Field(default="Online Payment Fee", min_length=1, max_length=120)
    flat_amount: Decimal = Decimal("0.00")
    percent: Decimal = Decimal("0.00")
    min_fee: Decimal = Decimal("0.00")
    max_fee: Decimal | None = None
    slabs: list[FeeSlabTier] = Field(default_factory=list)

    @field_validator("flat_amount", "percent", "min_fee", "max_fee", mode="before")
    @classmethod
    def _coerce(cls, v: Any) -> Decimal | None:
        return None if (v is None or v == "") else to_decimal(v)

class FeeConfigDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fee_bearer: FeeBearer = FeeBearer.PAYER
    gst_percent: Decimal = Decimal("18.00")
    convenience_fee_refundable: bool = False
    modes: dict[str, ModeFeeRule] = Field(..., min_length=1)

    @field_validator("gst_percent", mode="before")
    @classmethod
    def _coerce_gst(cls, v: Any) -> Decimal:
        return to_decimal(v)

    @model_validator(mode="after")
    def _check_modes(self) -> "FeeConfigDocument":
        self.modes = {k.strip().upper(): v for k, v in self.modes.items()}
        if "DEFAULT" not in self.modes:
            raise ValueError("Fee config must include a 'DEFAULT' fallback mode.")
        return self

    def to_canonical_dict(self) -> dict[str, Any]:
        return json.loads(self.model_dump_json())

@dataclass(frozen=True, slots=True)
class FeeBreakdownResult:
    payment_mode: PaymentInstrumentMode
    fee_bearer: FeeBearer
    base_amount: Decimal
    convenience_fee: Decimal
    gst_on_fee: Decimal
    total_convenience_charge: Decimal
    total_payable: Decimal
    estimated_merchant_fee: Decimal
    gst_percent: Decimal
    convenience_fee_refundable: bool
    applied_rule_label: str
    applied_rule_snapshot: dict[str, Any]
    config_version: int
    config_hash: str

    @property
    def base_amount_paise(self) -> int: return decimal_to_paise(self.base_amount)
    @property
    def convenience_fee_paise(self) -> int: return decimal_to_paise(self.convenience_fee)
    @property
    def gst_on_fee_paise(self) -> int: return decimal_to_paise(self.gst_on_fee)
    @property
    def total_convenience_charge_paise(self) -> int: return decimal_to_paise(self.total_convenience_charge)
    @property
    def total_payable_paise(self) -> int: return decimal_to_paise(self.total_payable)

def compute_fee_config_hash(config: FeeConfigDocument) -> str:
    return hashlib.sha256(json.dumps(config.to_canonical_dict(), sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def calculate_fee_breakdown(*, base_amount: Decimal | int | str, payment_mode: PaymentInstrumentMode, config: FeeConfigDocument, config_version: int = 1) -> FeeBreakdownResult:
    dec_base = to_decimal(base_amount)
    q_base = quantize_inr(dec_base)
    if dec_base != q_base or q_base <= ZERO:
        raise FeeCalculationError("Base amount must be > 0.00 with at most 2 decimals.")
    rule = config.modes.get(payment_mode.value) or config.modes["DEFAULT"]
    if rule.type == FeeRuleType.FLAT:
        raw_fee, min_f, max_f = rule.flat_amount, rule.min_fee, rule.max_fee
    elif rule.type == FeeRuleType.PERCENTAGE:
        raw_fee, min_f, max_f = (q_base * rule.percent) / HUNDRED, rule.min_fee, rule.max_fee
    else:
        tier = next((t for t in rule.slabs if t.up_to is None or q_base <= t.up_to), None)
        if tier is None:
            raise FeeCalculationError("No matching slab tier.")
        raw_fee = tier.flat_amount if tier.type == "FLAT" else (q_base * tier.percent) / HUNDRED
        min_f, max_f = tier.min_fee, tier.max_fee
    fee = max(quantize_inr(min_f), quantize_inr(raw_fee))
    if max_f is not None:
        fee = min(fee, quantize_inr(max_f))
    gst = quantize_inr((fee * config.gst_percent) / HUNDRED) if (fee > ZERO and config.gst_percent > ZERO) else ZERO
    charge = quantize_inr(fee + gst)
    if config.fee_bearer == FeeBearer.MERCHANT:
        c_fee, c_gst, c_tot, pay, m_fee = ZERO, ZERO, ZERO, q_base, charge
    else:
        c_fee, c_gst, c_tot, pay, m_fee = fee, gst, charge, quantize_inr(q_base + charge), ZERO
    return FeeBreakdownResult(
        payment_mode=payment_mode, fee_bearer=config.fee_bearer, base_amount=q_base,
        convenience_fee=c_fee, gst_on_fee=c_gst, total_convenience_charge=c_tot, total_payable=pay,
        estimated_merchant_fee=m_fee, gst_percent=quantize_inr(config.gst_percent),
        convenience_fee_refundable=config.convenience_fee_refundable, applied_rule_label=rule.label,
        applied_rule_snapshot=json.loads(rule.model_dump_json()), config_version=config_version,
        config_hash=compute_fee_config_hash(config),
    )

def compute_convenience_fee_paise_for_mode(base_fee_paise: int, payment_mode: str, config: FeeConfigDocument | None = None) -> tuple[int, int, str, str]:
    if base_fee_paise <= 0:
        return 0, 0, "FREE", "Free Registration (₹0)"
    norm = (payment_mode or "UPI").strip().upper()
    if norm not in SELECTABLE_PAYMENT_MODES:
        raise FeeCalculationError(f"Unsupported mode {payment_mode!r}.")
    cfg = config or FeeConfigDocument.model_validate(DEFAULT_FEE_CONFIG_DICT)
    b = calculate_fee_breakdown(base_amount=paise_to_decimal(base_fee_paise), payment_mode=PaymentInstrumentMode(norm), config=cfg)
    return b.total_convenience_charge_paise, b.total_payable_paise, norm, b.applied_rule_label
```

---

## 3. Option 4-B Split Engine + Percentage Residual Helper (`payment_engine/split_engine.py`)

```python
from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

@dataclass(frozen=True, slots=True)
class SettlementAccountSpec:
    account_id: int
    code: str
    display_name: str
    role: SettlementPartyRole
    is_active: bool
    easebuzz_account_label: str

@dataclass(frozen=True, slots=True)
class SplitItemAllocationInput:
    item_key: str
    title: str
    line_total: Decimal
    organizer_account: SettlementAccountSpec

@dataclass(frozen=True, slots=True)
class SplitAllocationLeg:
    account_id: int
    account_code: str
    display_name: str
    role: SettlementPartyRole
    easebuzz_account_label: str
    amount: Decimal
    item_keys: tuple[str, ...]

    def to_snapshot_dict(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id, "account_code": self.account_code,
            "display_name": self.display_name, "role": self.role.value,
            "easebuzz_account_label": self.easebuzz_account_label,
            "amount_inr": format_inr_decimal(self.amount),
            "amount_paise": decimal_to_paise(self.amount),
            "item_keys": list(self.item_keys),
        }

@dataclass(frozen=True, slots=True)
class SplitPlan:
    base_amount: Decimal
    convenience_charge: Decimal
    total_payable: Decimal
    legs: tuple[SplitAllocationLeg, ...]

    def to_easebuzz_split_payments(self, *, require_labels: bool = True) -> dict[str, float]:
        result: dict[str, float] = {}
        seen: dict[str, int] = {}
        running = ZERO
        for leg in self.legs:
            if leg.amount <= ZERO:
                continue  # CRITICAL: omit ₹0 legs so Easebuzz never rejects split_payments
            label = leg.easebuzz_account_label.strip()
            if not label:
                if require_labels:
                    raise SplitValidationError(f"Missing Easebuzz sub-merchant label for '{leg.display_name}'.")
                label = leg.account_code
            if label in seen and seen[label] != leg.account_id:
                raise SplitValidationError(f"Duplicate Easebuzz label '{label}' mapped to multiple accounts.")
            seen[label] = leg.account_id
            result[label] = float(format_inr_decimal(leg.amount))
            running = quantize_inr(running + leg.amount)
        if running != self.total_payable:
            raise SplitValidationError(f"Split sum {running} != total {self.total_payable}.")
        return result

def validate_and_build_splits(*, items: list[SplitItemAllocationInput], expected_base_amount: Decimal, convenience_charge: Decimal, expected_total_payable: Decimal, platform_convenience_account: SettlementAccountSpec | None, gateway: GatewayProvider | None = None, strict_gateway_labels: bool = False) -> SplitPlan:
    q_base, q_conv, q_tot = quantize_inr(to_decimal(expected_base_amount)), quantize_inr(to_decimal(convenience_charge)), quantize_inr(to_decimal(expected_total_payable))
    if not items or q_base <= ZERO or q_conv < ZERO or quantize_inr(q_base + q_conv) != q_tot:
        raise SplitValidationError("Invalid split totals.")
    grouped: OrderedDict[int, tuple[SettlementAccountSpec, Decimal, list[str]]] = OrderedDict()
    items_sum = ZERO
    for it in items:
        q_line = quantize_inr(to_decimal(it.line_total))
        if q_line <= ZERO or not it.organizer_account.is_active or it.organizer_account.role != SettlementPartyRole.ORGANIZER:
            raise SplitValidationError(f"Item '{it.title}' requires an active ORGANIZER settlement account.")
        items_sum = quantize_inr(items_sum + q_line)
        if it.organizer_account.account_id in grouped:
            spec, prev, keys = grouped[it.organizer_account.account_id]
            keys.append(it.item_key)
            grouped[it.organizer_account.account_id] = (spec, quantize_inr(prev + q_line), keys)
        else:
            grouped[it.organizer_account.account_id] = (it.organizer_account, q_line, [it.item_key])
    if items_sum != q_base:
        raise SplitValidationError("Item sum does not match expected base.")
    legs = [SplitAllocationLeg(s.account_id, s.code, s.display_name, SettlementPartyRole.ORGANIZER, s.easebuzz_account_label, amt, tuple(ks)) for s, amt, ks in grouped.values()]
    if q_conv > ZERO:
        if platform_convenience_account is None or not platform_convenience_account.is_active or platform_convenience_account.role != SettlementPartyRole.PLATFORM_CONVENIENCE:
            raise SplitValidationError("Active PLATFORM_CONVENIENCE account required when convenience_charge > 0.")
        legs.append(SplitAllocationLeg(platform_convenience_account.account_id, platform_convenience_account.code, platform_convenience_account.display_name, SettlementPartyRole.PLATFORM_CONVENIENCE, platform_convenience_account.easebuzz_account_label, q_conv, ("convenience_fee",)))
    plan = SplitPlan(base_amount=q_base, convenience_charge=q_conv, total_payable=q_tot, legs=tuple(legs))
    if strict_gateway_labels and gateway == GatewayProvider.EASEBUZZ:
        plan.to_easebuzz_split_payments(require_labels=True)
    return plan

def allocate_percentage_splits(*, total_amount: Decimal, shares_percent: list[tuple[str, Decimal]]) -> list[tuple[str, Decimal]]:
    """Percentage split with deterministic ₹0.01 rounding residual assigned to the first share."""
    q_total = quantize_inr(to_decimal(total_amount))
    parsed = [(k, to_decimal(p)) for k, p in shares_percent]
    if quantize_inr(sum((p for _, p in parsed), ZERO)) != HUNDRED:
        raise SplitValidationError("Percentage shares must sum to 100.00%.")
    allocated = [(k, quantize_inr((q_total * p) / HUNDRED)) for k, p in parsed]
    remainder = quantize_inr(q_total - sum((a for _, a in allocated), ZERO))
    if remainder != ZERO:
        allocated[0] = (allocated[0][0], quantize_inr(allocated[0][1] + remainder))
    return allocated
```

---

## 4. Unique `txnid` Generator (`payment_engine/txnid.py`), Pipe-Safe Easebuzz SHA-512 & Hosted Redirect

```python
# backend/app/payment_engine/txnid.py — Guaranteed unique <=40-char alphanumeric txnid per attempt
from datetime import UTC, datetime
import hashlib, hmac, re, secrets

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
        raise TxnIdError("Invalid txnid format: must be 8–40 safe chars (A-Z, a-z, 0-9, '_' or '-').")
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

```python
# payment_engine/gateways/easebuzz.py (key functions)
import hashlib, hmac, re
from typing import Any

_UNSAFE_RE = re.compile(r"[|\r\n\x00-\x1f\x7f]+")
_SHOW_MODE = {"UPI": "UPI", "DEBIT_CARD": "DC", "CREDIT_CARD": "CC", "NETBANKING": "NB", "WALLET": "MW"}

def sanitize_easebuzz_field(value: str | None, *, max_len: int = 120) -> str:
    return re.sub(r"\s+", " ", _UNSAFE_RE.sub(" ", (value or "").strip())).strip()[:max_len]

def compute_easebuzz_initiate_hash(*, key: str, salt: str, txnid: str, amount_str: str, productinfo: str, firstname: str, email: str, udfs: tuple[str, ...] = ("",) * 10) -> str:
    padded = tuple((udfs[i] if i < len(udfs) else "") for i in range(10))
    return hashlib.sha512("|".join([key, txnid, amount_str, productinfo, firstname, email, *padded, salt]).encode()).hexdigest().lower()

def compute_easebuzz_reverse_hash(*, key: str, salt: str, status: str, txnid: str, amount_str: str, productinfo: str, firstname: str, email: str, udfs: tuple[str, ...] = ("",) * 10, additional_charges: str = "") -> str:
    padded = tuple((udfs[i] if i < len(udfs) else "") for i in range(10))
    parts = [salt, status, *reversed(padded), email, firstname, productinfo, amount_str, txnid, key]
    if (add := (additional_charges or "").strip()):
        parts = [add, *parts]
    return hashlib.sha512("|".join(parts).encode()).hexdigest().lower()

def verify_easebuzz_reverse_hash(payload: dict[str, Any], *, key: str, salt: str) -> bool:
    received = str(payload.get("hash") or "").strip().lower()
    if len(received) != 128:
        return False
    udfs = tuple(str(payload.get(f"udf{i}") or "") for i in range(1, 11))
    add = str(payload.get("additional_charges") or "").strip()
    args = dict(key=key, salt=salt, status=str(payload.get("status") or ""), txnid=str(payload.get("txnid") or ""), amount_str=str(payload.get("amount") or ""), productinfo=str(payload.get("productinfo") or ""), firstname=str(payload.get("firstname") or ""), email=str(payload.get("email") or ""), udfs=udfs)
    if hmac.compare_digest(compute_easebuzz_reverse_hash(**args, additional_charges=add), received):
        return True
    # Live Easebuzz quirk: sends additional_charges="0.00" while signing without prepending it
    if add in {"0", "0.0", "0.00"}:
        return hmac.compare_digest(compute_easebuzz_reverse_hash(**args, additional_charges=""), received)
    return False

def compute_easebuzz_retrieve_hash(*, key: str, txnid: str, salt: str) -> str:
    return hashlib.sha512(f"{key}|{txnid}|{salt}".encode()).hexdigest().lower()
```

```typescript
// frontend/src/lib/easebuzz.ts — Host-allowlisted full-page Easebuzz checkout redirect
export type EasebuzzEnv = 'test' | 'prod';
const ALLOWED_PREFIXES = ['https://pay.easebuzz.in/pay/', 'https://testpay.easebuzz.in/pay/'] as const;

export function redirectToEasebuzzCheckout(params: { accessKey: string; env?: EasebuzzEnv; checkoutUrl?: string | null }): void {
  const base = params.env === 'prod' ? 'https://pay.easebuzz.in/pay' : 'https://testpay.easebuzz.in/pay';
  const candidate = params.checkoutUrl?.trim() || `${base}/${encodeURIComponent(params.accessKey.trim())}`;
  if (!ALLOWED_PREFIXES.some((p) => candidate.startsWith(p))) {
    throw new Error('Invalid Easebuzz checkout URL.');
  }
  window.location.assign(candidate);
}
```

---

## 5. Dedicated `surl`/`furl` Router & `pt_sync.py` Contract

- **Dedicated Callback Routes (`routers/checkout.py`):**
  - `POST /api/v1/payments/callback/easebuzz/success`, `POST /api/v1/payments/callback/easebuzz/failure`, and `POST /api/v1/payments/callback/easebuzz` all call one shared `_handle_easebuzz_browser_callback()` that **never trusts the URL route** — it verifies the SHA-512 reverse hash + live Easebuzz `v2.1/retrieve`, settles monotonically, and returns `303 See Other` to `/register/success/{uuid}?token={hmac}` (if confirmed) or `/register/payment-status?status={pending|cancelled|expired|failed|error}&txnid=...&slug=...&reason=...`.
  - Matching `GET` fallbacks redirect browser refreshes cleanly to `/register/payment-status?status=pending&txnid=...`.
- **Unified PT + Sub-Order Mirror (`payment_engine/pt_sync.py`):**
  - On order creation: `upsert_pt_and_sub_order_for_single_order()` creates/updates the parent `PaymentTransaction` + linked `PaymentTransactionItem`, marks prior unpaid `PaymentGatewayAttempt` rows `SUPERSEDED`, and appends the new `txnid` attempt.
  - On confirmation: `sync_pt_on_single_order_confirmed()` locks PT + attempt, flags distinct second captures `DUPLICATE_PAID_NEEDS_REFUND` + `needs_reconciliation=True`, stamps `payment_mode_mismatch`, and preserves monotonic `SUCCESS`.
  - On non-success: `sync_pt_on_single_order_status()` updates only when PT is not already `SUCCESS` and `tx.active_txnid == attempt.txnid`.

> **Complete Full-Length Backend + Frontend Copy-Paste Code (incl. `pt_sync.py`, `PaymentStatusPage.tsx`, `MockCheckoutPanel`, `RuntimePaymentModeCard`, `BankVaultRevealModal`, and Pytest suite):** See [../../payments/templates/backend-payment-engine-complete-pack.md](../../payments/templates/backend-payment-engine-complete-pack.md) and [../../payments/templates/frontend-checkout-status-and-admin-ops-pack.md](../../payments/templates/frontend-checkout-status-and-admin-ops-pack.md).
