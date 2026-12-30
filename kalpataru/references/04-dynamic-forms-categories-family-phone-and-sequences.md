# Ref 04 — Categories, Dynamic Form Studio, Family-Safe Mobile Rules & Sequences

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Starter Code:** [dynamic-forms-and-onfees2027-ui-pack.md](../templates/dynamic-forms-and-onfees2027-ui-pack.md)

---

## 1. Division Schedules, Confirmed Caps, Fee-Race Guard & Offline Walk-In Desk

### Seeded KPL 2027 Divisions (`models/category.py`, `kpl_constants.py`)

| `slug` | Display Title | `entry_fee_paise` | Age Bounds (`min`..`max`) | Confirmed Cap (`max_registrations`) | Extra Division Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `men` | Men | `100000` (`₹1,000`) | `18` .. `None` | `216` players | Gender locked `Male`; Adult T-shirt sizes (`S..XXL`); 1 mobile per division |
| `women` | Women | `100000` (`₹1,000`) | `18` .. `None` | `90` players | Gender locked `Female`; Adult T-shirt sizes (`S..XXL`); 1 mobile per division |
| `boys` | Boys | `80000` (`₹800`) | `None` .. `17` | `None` (Unlimited) | `Std. 5–10` required; Guardian + Child ID Card required; Kids sizes (`24..34`, `XS..M`) |
| `girls` | Girls | `80000` (`₹800`) | `None` .. `17` | `None` (Unlimited) | `Std. 5–10` required; Guardian + Child ID Card required; Kids sizes (`24..34`, `XS..M`) |
| `senior-citizen` | Senior Citizens | `80000` (`₹800`) | `60` .. `None` | `36` players | Gender selectable (`Male`/`Female`); eligible to also register in `men` |

- **Window & Confirmed-Only Cap Enforcement (`evaluate_category_availability`):**
  - Evaluates `is_open` AND UTC `opens_at` / `closes_at` → `OPEN` | `CLOSED` | `NOT_STARTED` | `ENDED` | `FULL` (`Filling fast` badge when `spots_remaining / max_registrations <= 0.15`).
  - Only `payment_status == 'PAID'` rows consume capacity (`confirmed_count`), so abandoned `PENDING` checkouts never exhaust division seats. Re-checked inside `SELECT ... FOR UPDATE` on payment capture; if a late capture lands after the cap fills, payment is still recorded cleanly with `"CAPACITY_OVERFLOW_REVIEW"` in `policy_flags`.
- **Mid-Form Admin Fee Edit Guard:** `CreateOrderPayload` includes `expected_fee_paise`. If an admin updates `entry_fee_rupees` while a resident has the form open, `/create-order` returns `409 Conflict` with header `X-Updated-Fee-Paise` so the UI refreshes the exact fee before charging.
- **Offline Committee Walk-In Desk (`routers/admin.py`):**
  - `POST /api/v1/admin/registrations/direct` creates an immediately `PAID` registration (`DIRECT_BANK`, `DIRECT_UPI`, `CASH`, `CHEQUE`) with optional photo/ID-card (`admin_override` supported) and allocates gapless `receipt_no` + `sequence_no`.
  - `POST /api/v1/admin/registrations/{uuid}/record-direct-payment` converts an existing unpaid `PENDING`/`FAILED` draft to `PAID`.

---

## 2. Dynamic Form Studio (`models/dynamic_form.py`, `services/dynamic_forms.py`)

Allows organizers to launch side-tournaments, workshops, or community events in under 60 seconds without migrations:

| Table / Component | Architecture & Capabilities |
| :--- | :--- |
| **`form_templates`** (`form_templates_catalog.py`) | 6 seeded templates: `cricket-tournament` (`₹500`), `kabaddi-tournament` (`₹400`), `football-tournament` (`₹500`), `general-sports` (`₹300`), `community-event` (`₹250`), plus `custom-blank-form` (`₹0` default, core identity only). |
| **`published_forms`** | Unique `public_slug` (`{slug}-{8hex}`), `entry_fee_paise >= 0` (`₹0` free events supported!), `show_on_home`, `max_registrations`, `opens_at`, `closes_at`, `settlement_account_id`, and `config_overrides` JSONB (`enabled_section_ids`, `disabled_field_keys`, `custom_fields` `<= 25`). |
| **Core Identity Lock** | Section `0` (`full_name` + `mobile`) has `locked = True` ("Always ON") so confirmation receipts, `/recover` lookup, and duplicate blocking work uniformly across every custom form. |
| **10 Field Types + Presets** | `text`, `textarea`, `number`, `select`, `radio`, `checkbox`, `date`, `phone`, `email`, `photo` (wired to the 3-model ONNX `/photos/upload` pipeline with `form_slug` scoping!). `CustomFieldsBuilder.tsx` includes 1-click presets (`T-Shirt Size`, `Team Name`, `Emergency Contact`, `Wing / Tower`, `Food Preference`). |
| **`form_registrations` & `form_payment_attempts`** | Generates `REG-{YEAR}-{6CHAR}` codes (`ABCDEFGHJKLMNPQRSTUVWXYZ23456789`). When `entry_fee_paise == 0`, `/create-order` confirms `PAID` immediately (`zero_fee_confirmed = True`) and mints `receipt_no` + `sequence_no` with zero gateway round-trip. Paid forms track every retry/mode switch in `form_payment_attempts` (`0018`). |
| **Split-Studio & Lifecycle** | `AdminFormsPage.tsx` renders a side-by-side editor + live `DynamicFormRenderer` (`mode="preview"`). Supports 1-click `POST /admin/forms/{id}/duplicate` and safe `DELETE /admin/forms/{id}` (`409` if `PAID` submissions exist). |

---

## 3. Family-Safe Mobile Uniqueness & `/api/v1/phone/check` Matrix (`0011` → `0014` → `eaf8c49`)

- **Strict Indian Mobile Sanitizer (`schemas/registration.py`):** Strips `+91`/`0`/spaces/hyphens, enforces `^[6-9]\d{9}$` stored as `+91XXXXXXXXXX`, and blocks **5 classes of dummy numbers** (`is_dummy_indian_mobile`): `_KNOWN_DUMMY_MOBILES` (`9876543210..6655443322`), all-identical digits (`9999999999`), `6+` consecutive identical digits (`9800000000`), `4+` alternating 2-digit runs (`9898989898`, `9810101010`), `5` paired double-digits (`9988776655`), and `6+` ascending/descending runs (`9123456789`, `9812345678`).
- **Domain Enums, Cross-Field Rules & Canonical Keys (`models/registration.py`, `schemas/registration.py`):**
  - `PlayingRole` (`Batsman`, `Bowler`, `All-rounder`, `Wicketkeeper`, `None of the Above`), `ExperienceLevel` (`Beginner`, `Intermediate`, `Experienced` — enforced `played_before == False => experience == 'Beginner'`), `wish_to_be_captain` (`bool`), `tshirt_name` (`2..20` uppercase letters/spaces/`.`/`'`/`-`), `age` (`5..100` integer, `bool`/`float` rejected), and `ConfigDict(extra="ignore")` on `RegistrationInput` (drops forged `fee_paise`) vs `extra="forbid"` on unlock/recover schemas.
  - `canonicalize_name_key()` lowercases & strips `.'-`; `canonicalize_flat_key(flat_no, wing)` normalizes `wing="A", flat="1204"` == `"A-1204"` == `"A1204"`; `format_display_wing_flat()` renders `"A-1204"` without doubling `"A-A-1204"`. Every row stamps `consent_version` (`"2027-v2"`) + `consent_text_hash` (`SHA-256` over DPDP consent + 8 canonical guidelines).
- **4-Tier Family-Safe Uniqueness Decision Matrix (`POST /api/v1/phone/check` & `/create-order`):**

| Scenario Submitted | Scope | `/phone/check` Response | `/create-order` Result | Underlying Index / Rule |
| :--- | :--- | :--- | :--- | :--- |
| Same mobile in **same Adult** division (`men`/`women`/`senior-citizen`) | `category:men` | `available: false` | `409 Conflict` | Adult 1-mobile-per-division lock (`services/payments.py`) |
| Father's mobile (`men` PAID) used for son in `boys` | `category:boys` | `available: true` | `200 OK` | Cross-division parent-to-child allowed (`men` ↔ `boys` only blocks **same** `(flat, name)`) |
| Father's mobile used for **2nd sibling** (`Kabir`) in `boys` | `category:boys` | `available: true`, `existing_family_count: 1`, `warning: "Sibling..."` | `200 OK` | `uq_registrations_paid_mobile_name_category` keys on `(category_id, mobile, normalized_name_key)` |
| **Same child** (`Aarav`) re-submitted via **Mother's SIM** (even with flat typo!) | `category:boys` | `available: false` | `409 Conflict` *(no `receipt_no` leaked)* | Cross-parent check across `mobile`, `father_mobile`, `mother_mobile` + `normalized_name_key` |
| **Same child** (`Aarav`) re-submitted with **3rd SIM** & `"A/1002"` variant flat | `category:boys` | `available: false` | `409 Conflict` | `uq_registrations_paid_flat_name_category` (`canonical_flat_key` strips `-/\s`) |
| Same mobile on **same** Dynamic Form (`form_a`) vs **different** Form (`form_b`) | `form:{slug}` | `false` on `A` / `true` on `B` | `409` on `A` / `200` on `B` | `uq_form_registrations_paid_form_dedupe` scoped per `form_id` |

- **Kid-Only Single-Parent-Friendly Guardian Isolation & Sibling Confirmation UX (`eaf8c49`, `RegisterPage.tsx`):** Parent/Guardian inputs (`father_name`/`father_mobile`, `mother_name`/`mother_mobile`, with 1-tap `"Same as Primary Mobile"` copy buttons) and `ChildIdCardUpload` are rendered and accepted **only** on `boys` & `girls` (stripped on adult categories to prevent `sessionStorage` draft bleed). Requiring **at least one** complete parent `(name + mobile)` pair (and rejecting half-filled pairs) supports single-parent families cleanly. When `/phone/check` returns `existing_family_count >= 1`, `RegisterPage.tsx` requires ticking an explicit `sibling-confirm-checkbox` banner before order creation so parents never accidentally double-register the same child.

---

## 4. Gapless Receipt & Per-Scope Sequence Counters (`models/counter.py`)

`allocate_next_counter(db, counter_name, initial_last_value)` executes `SELECT ... FOR UPDATE` (inserting with `ON CONFLICT DO NOTHING` on first use) inside the `PAID` confirmation transaction:

| Counter Key (`counters.name`) | Seed `last_value` | First Allocated Value | Assigned Column & Purpose |
| :--- | :--- | :--- | :--- |
| `'receipt_no'` | `1200` | `1201` | Global sequential official receipt number across KPL categories & paid/free forms. |
| `'category_seq:{category_id}'` | `0` | `1` | Per-division auction/roster serial number (`registrations.sequence_no`, `#1..216`). |
| `'form_seq:{form_id}'` | `0` | `1` | Per-event participant serial number (`form_registrations.sequence_no`, `#1..N`). |
