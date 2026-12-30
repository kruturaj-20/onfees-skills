# Payment Ref 01 — Exact Money, Convenience-Fee (`18%` GST) Engine & Option 4-B Multi-Party Splits

> **Back to Payments Master:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Starter Code:** [backend-payment-engine-complete-pack.md](../templates/backend-payment-engine-complete-pack.md)

---

## 1. Exact Monetary Representation Rules

| Layer | Portal / Split Checkout (`paise`) | Enterprise ERP / GL (`Numeric`) |
| :--- | :--- | :--- |
| **PostgreSQL Column** | `Integer` / `BigInteger` (`100` paise = `₹1.00`) with `CHECK` constraints (`base_amount_paise > 0`, `total_payable_paise = base + conv + gst`) | `Numeric(12, 2)` with `CHECK (amount >= 0)` + immutable trigger |
| **Python Arithmetic** | `Decimal("0.01")` quantized with `ROUND_HALF_UP`; `to_decimal()` raises `FeeCalculationError` if passed `float` or `bool` | Same `Decimal` quantization; never cast to `float` for calculations |
| **TypeScript / React Preview** | Integer paise + `parseDecimalHundredths()` (parses `"1.50"` → `150` bps, `"18.00"` → `1800` bps via regex without `Number(str) * 100` float drift) | Same integer-hundredths formatting + `.tabular-mono` (`font-variant-numeric: tabular-nums`) |
| **Gateway Wire Format** | Exact 2-decimal string `format_inr_decimal(amount)` (e.g. `"1005.90"`); JSON split dict `{label: float("1000.00")}` validated against `Decimal` sum | Same exact 2-decimal string at gateway adapter boundary |

---

## 2. Configurable Versioned Fee & GST Engine (`fee_engine.py`)

Never hardcode convenience fees or GST percentages inside checkout endpoints. Store versioned schedules in `payment_fee_configs`:
- **Active Singleton Index:** `uq_payment_fee_configs_active ON payment_fee_configs (is_active) WHERE is_active = true`.
- **Immutable History:** Admin updates (`PUT /api/v1/admin/payment-engine/fee-config`) deactivate the old version and insert `version + 1` with deterministic SHA-256 `config_hash` (`compute_fee_config_hash()`).
- **Frozen Per-Transaction Snapshot:** Every `PaymentTransaction` freezes `fee_config_version`, `fee_config_hash`, `fee_rule_snapshot` (JSONB), `fee_bearer`, and `convenience_fee_refundable` so later schedule edits never alter historical transactions.

### Supported Rule Types (`ModeFeeRule` — `extra="forbid"`)
1. **`FLAT`:** Fixed rupee fee (`flat_amount`), clamped to `[min_fee, max_fee]`.
2. **`PERCENTAGE`:** `(base_amount * percent) / 100` (`0..25%`), quantized `ROUND_HALF_UP`, clamped to `[min_fee, max_fee]`.
3. **`SLAB`:** Strictly increasing `up_to` thresholds ending with a mandatory catch-all tier (`up_to = None`); each tier independently chooses `"FLAT"` or `"PERCENTAGE"` + its own `[min_fee, max_fee]`.

### Default Production Fee Schedule (Kalpataru Live Defaults)
| Instrument (`PaymentInstrumentMode`) | Type | Fee Rate | GST (`18%` on fee) | Example on `₹1,000.00` Base |
| :--- | :--- | :--- | :--- | :--- |
| `UPI` | `FLAT` | `₹5.00` | `₹0.90` | `₹1,005.90` (`+₹5.90`) |
| `NETBANKING` | `FLAT` | `₹15.00` | `₹2.70` | `₹1,017.70` (`+₹17.70`) |
| `DEBIT_CARD` | `PERCENTAGE` | `1.50%` | `₹2.70` | `₹1,017.70` (`+₹17.70`) |
| `CREDIT_CARD` | `PERCENTAGE` | `1.50%` | `₹2.70` | `₹1,017.70` (`+₹17.70`) |
| `DEFAULT` *(required fallback)* | `PERCENTAGE` | `1.50%` | `₹2.70` | `₹1,017.70` (`+₹17.70`) |

- **`WALLET`:** Retained in enum/config for backward compatibility, excluded from `SELECTABLE_PAYMENT_MODES` (`UPI`, `NETBANKING`, `DEBIT_CARD`, `CREDIT_CARD`) in public checkout UIs.
- **Free Orders (`base_fee_paise <= 0`):** `compute_convenience_fee_paise_for_mode()` immediately returns `(0, 0, "FREE", "Free Registration (₹0)")` and bypasses the payment gateway completely.

### Fee Bearer Toggle (`FeeBearer`)
- **`PAYER` (Default):**
  - `total_convenience_charge = convenience_fee + gst_on_fee`
  - `total_payable = base_amount + total_convenience_charge`
  - `estimated_merchant_fee = 0.00`
  - Organizer settlement receives **`100%` of `base_amount`** (`gateway_fee_paise = 0`, `net_amount_paise = fee_paise`).
- **`MERCHANT` (Absorbed):**
  - `convenience_fee = 0.00`, `gst_on_fee = 0.00`, `total_convenience_charge = 0.00`
  - `total_payable = base_amount`
  - `estimated_merchant_fee = computed_fee + computed_gst` (recorded for treasury net reporting).

### Mid-Checkout Price / Rule Change Guard (`409 Conflict`)
When an admin edits a category fee or fee schedule while a payer has the checkout page open:
- **Multi-item `/api/v1/checkout/initiate`:** Compares `expected_fee_config_hash` (via `hmac.compare_digest`) and `expected_total_payable_paise`. On mismatch, returns **`409 Conflict`** with headers:
  - `X-Updated-Total-Paise: <new_total_paise>`
  - `X-Updated-Fee-Config-Hash: <new_sha256>`
- **Single-order `/api/v1/payments/create-order`:** Compares `expected_fee_paise`. On mismatch, returns **`409 Conflict`** with `X-Updated-Fee-Paise` so the UI immediately re-quotes before redirecting to the gateway.

---

## 3. Option 4-B Multi-Party Split Settlement Engine (`split_engine.py`)

Every settlement recipient lives in `settlement_accounts` with strict PostgreSQL partial unique indexes:
- `role IN ('ORGANIZER', 'PLATFORM_CONVENIENCE')`
- **Singleton Platform Account:** `uq_settlement_accounts_singleton_platform ON (role) WHERE role = 'PLATFORM_CONVENIENCE' AND is_active = true`.
- **Default Organizer Account:** `uq_settlement_accounts_default_organizer ON (role) WHERE role = 'ORGANIZER' AND is_default = true`.
- **Per-Event Routing Override:** `categories.settlement_account_id` and `published_forms.settlement_account_id` optionally point to another active `ORGANIZER` account (or `NULL` → default organizer). Attempts to point any event to `PLATFORM_CONVENIENCE` are rejected with **`400 Bad Request`**.

### Pre-Initiation Split Algorithm (`validate_and_build_splits`)
1. **Resolve & Validate Items:** Every line item must have `line_total > 0`, `organizer_account.is_active == True`, and `organizer_account.role == ORGANIZER`.
2. **Aggregate Organizer Legs:** Multiple items targeting the same `account_id` merge into one `SplitAllocationLeg` in deterministic first-seen order (`OrderedDict`), preserving all `item_keys`.
3. **Attach Platform Leg Only When `convenience_charge > ₹0.00`:** Requires an active `PLATFORM_CONVENIENCE` account; when `convenience_charge == ₹0.00`, no platform leg is created.
4. **Hard Sum Invariant:** Assert `sum(leg.amount) == expected_total_payable` to the exact paisa (`Decimal("0.00")`).
5. **Gateway Serialization (`SplitPlan.to_easebuzz_split_payments(require_labels=True)`):**
   - Skips any leg with `amount <= 0` (Easebuzz rejects `0.0` split values).
   - Rejects missing `easebuzz_account_label` in live mode and rejects duplicate labels mapped to two different `account_id`s.
   - Re-verifies running `Decimal` sum equals `total_payable` before returning `{label: float_rupees}`.
6. **Percentage Split Residual Reconciliation (`allocate_percentage_splits`):**
   - When an application splits revenue by percentage (e.g. `33.33% / 33.33% / 33.34%` marketplace/partner splits), validates `sum(shares) == Decimal("100.00")`, quantizes each leg `ROUND_HALF_UP`, and adds any `±₹0.01` rounding residual deterministically to leg `[0]`.

---

## 4. Official Receipt vs Convenience-Fee Separation Rule (`eef1994`)

In fee portals where the organizer is a society, college, club, or non-profit and the platform collects convenience fee + GST into a separate `PLATFORM_CONVENIENCE` sub-merchant account:
- **Checkout Breakdown, PT Ledger & Split Summary:** Show full itemized `Base Entry Fee + Convenience Fee + 18% GST = Total Payable`.
- **Official Organizer PDF Receipt (`pdf_receipt.py`, `pdf_form_receipt.py`):** Print **only `fee_paise` (Base Entry Fee)** as the sum received by the organizer (`"the sum of rupees ..."` and the `₹` box), because the convenience charge + GST settles directly to the platform account rather than the organizer's books.
- **When Using `MERCHANT` Bearer:** `base_fee == total_payable`, so both figures match naturally.
