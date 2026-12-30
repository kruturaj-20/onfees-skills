---
name: onfees
description: >-
  OnFees full-stack engineering system with isolated blueprints, UI tokens, starter packs,
  linters, and postmortems for phd (multi-tenant ERP, RLS, RBAC, dynamic forms, GL, mwg-* UI),
  kalpataru (event/fee portals, Easebuzz splits + GST, ONNX KYC, OnFees 2027 UI), and payments
  (dedicated end-to-end payment engine: Easebuzz splits + 18% GST, Mock/Beta/Prod switcher, key
  isolation, PT sub-orders, SURL/FURL status recovery, AES-GCM vault, double-entry GL, refunds &
  Tally XML). Use to build, extend, redesign, or audit any OnFees, PhD, Kalpataru/KPL, ERP,
  payment gateway, split-settlement, or fee app.
---

# OnFees Engineering System (`onfees` · v2.2)

Builds complete, production-verified multi-tenant ERPs, academic/enterprise workflow platforms, public split-payment registration portals, and standalone payment/billing engines from zero to deploy—from PostgreSQL triggers and `AES-256-GCM` vaults down to `14px` `tabular-nums` UI craft.

---

## Iron Laws

1. **NO COMPLETION CLAIMS WITHOUT FRESH RUNTIME & AUDIT EVIDENCE** (`onfees-audit.py` `0 FAIL` + live `/health` + `pytest` + `tsc -b && vite build`).
2. **NO SILENT PATTERN MIXING ACROSS TRACKS** — pick `phd`, `kalpataru`, `payments`, or an explicit `hybrid` bridge upfront.
3. **NO STUBS, PLACEHOLDERS, OR HALF-WIRED SCREENS** — every table, migration, seed, endpoint, modal, PDF, and export ships end-to-end.

---

## The OnFees Floor (12 Unwaivable Rules — Micro to Macro)

1. **Exact Money Only:** Use `Numeric(12, 2)` + append-only ledger triggers (`phd`) or integer `paise` + `Decimal("0.01")` `ROUND_HALF_UP` (`kalpataru` / `payments`). Never run money math in `float`, never trust client-submitted fee totals or `surl` route hints, and omit `₹0` legs from gateway `split_payments`.
2. **Race-Proof Gapless Counters, Key Isolation & Locks:** Isolate Beta vs Production gateway keys (`EASEBUZZ_BETA_*` vs `EASEBUZZ_PROD_*`), hard-lock Mock/Beta OFF when `APP_ENV=production`, acquire sorted `pg_advisory_xact_lock` on order creation, lock `Registration`/PT + `counters` `FOR UPDATE` upon `PAID` capture (`RCP/` or `1201+`), and verify reverse hashes via `hmac.compare_digest` (incl. `additional_charges="0.00"` fallback).
3. **Kernel-Grade Isolation & Auth:** Index every `institute_id` FK, enforce **both** `ENABLE` and `FORCE ROW LEVEL SECURITY` with transaction-local `set_config(..., true)`, and add `WITH (security_invoker = true)` on SQL views (`phd`); or use `Argon2id` + `HttpOnly`/`SameSite=Strict` JWT cookies + `X-CSRF-Token` (`kalpataru`). Return `404` (never `403`) on out-of-scope UUIDs.
4. **Tailwind v4 & Sticky-Safe Overflow:** Declare all colours and fonts in `@theme` / `:root` inside `index.css` via `@tailwindcss/vite` (zero Tailwind v3 `tailwind.config.*`). Set `overflow-x: clip` (never `overflow-x: hidden`, which breaks `position: sticky`) on `html, body`.
5. **Typography & Indic/Currency Legibility:** Enforce `>= 14px` (`0.875rem`) on inputs, selects, and table cells, `tabular-nums` on every `₹` amount, phone, and receipt number, `:lang(mr) { line-height: 1.65 }`, and bundled TTFs (`DejaVuSans` for `₹`, `NotoSansDevanagari` + `uharfbuzz` for Marathi) in ReportLab—never Type-1 `Helvetica` for `₹`.
6. **Deferred `:user-invalid` & Safe i18n:** Style `:user-invalid` (never bare `:invalid`), keep `role="status"` live regions **outside** `<button>` tags, and mutate `Text.data` in-place via `WeakMap` (never DOM-wrapping `<span>`s that crash React 19 `removeChild`).
7. **Native `<dialog>`, `@container` Tables & `min-h-0` Scroll:** Build modals and slide-over dossiers on `<dialog>` (`showModal()`); wrap tables in `@container` containers (sticky desktop header → stacked mobile `data-label` cards); apply `flex-1 min-h-0 overflow-y-auto` on scrollable panes.
8. **Paste-Safe Indian Mobiles:** Strip `+91`, leading `0`, spaces, and hyphens inside `onPaste` + `onChange` **before** 10-digit clamping, block 5-class dummy numbers (`9999999999`, `9876543210`, `9898989898`), and loop `.scalars().all()` on multi-row phone logins.
9. **Async ORM Eager Safety:** Load related entities explicitly with `selectinload()` and guard optional relations with `sa_inspect(row).unloaded` before reading attributes in serializers, PDFs, or `.xlsx` exporters (prevents `MissingGreenlet`).
10. **Cryptographic At-Rest PII & Safe Exports:** Encrypt bank accounts, UPI IDs, and minor ID cards with `HKDF-SHA256` + `AES-256-GCM` (30s auto-hide on Admin reveal); mask PII via `PiiRedactingFilter`; prepend UTF-8 BOM (`\ufeff`) and prefix `'` before `= + - @ \t \r` on CSV/Excel cells.
11. **Canonical UTC Storage, IST Presentation:** Persist `DateTime(timezone=True)` in UTC; format every user-facing UI, PDF, and export timestamp in `Asia/Kolkata` (`DD MMM YYYY, hh:mm A IST`).
12. **Deterministic Gate Sweep:** Run `scripts/onfees-audit.py` (`18` automated gates) and resolve every `FAIL` before hand-off.

> **Side-by-Side Code Contrasts:** Read [`./references/critical-anti-patterns.md`](./references/critical-anti-patterns.md) for `Incorrect` vs `Correct` snippets across all `CRITICAL` rules above.

---

## Anti-Rationalization Guardrails (Red Flags — Stop & Correct Immediately)

When building large multi-module ERPs, portals, or payment systems, watch for these corner-cutting thoughts and reject them on sight:

| Agent Excuse / Rationalization | Reality in Production | Mandatory Action |
| :--- | :--- | :--- |
| *"I'll build the core 3 modules thoroughly and leave clean stubs/coming-soon tabs for the rest."* | Half-wired tabs fail user workflows and break downstream stage-gating/exports. | Implement every requested desk, modal, API route, and export end-to-end. |
| *"I'll trust `/callback/easebuzz/success` directly or share one Easebuzz key across beta and prod."* | Spoofed SURL POSTs forge free receipts and beta/prod key bleed breaks live checkout. | Verify SHA-512 (incl. `"0.00"` fallback) + S2S `v2.1/retrieve` on every callback and isolate `EASEBUZZ_BETA_*` / `EASEBUZZ_PROD_*`. |
| *"I'll store the admin token in `localStorage` / skip `FORCE RLS` for simplicity first."* | Retrofitting cookie CSRF or kernel RLS across 30+ routes later causes regressions. | Wire `FORCE RLS` (`phd`) or `HttpOnly`+`X-CSRF-Token` (`kalpataru`) in Phase 1 from the starter pack. |
| *"Standard `Helvetica` / browser print is fine for receipts right now."* | `Helvetica` prints black `■` boxes for `₹` (`U+20B9`) and breaks Devanagari conjuncts. | Run `bootstrap-assets.py` and register `DejaVuSans` or `NotoSans*` + `uharfbuzz` from day one. |
| *"I checked the code carefully by reading it; it should compile and pass."* | Unrun async SQLAlchemy migrations, missing imports, and TS strict errors hide in prose inspection. | Execute `onfees-audit.py`, `alembic upgrade head`, `pytest`, and `npm run build` and cite real output. |

---

## Step 1 — Resolve Mode & Scaffold

| Mode | Trigger | Execution Path |
| :--- | :--- | :--- |
| **`build`** *(New App)* | Build a new ERP, admission system, event/fee portal, or payment engine from scratch | 1. Output **Build Blueprint Block** (Step 3).<br>2. Run [`./scripts/onfees-scaffold.py`](./scripts/onfees-scaffold.py) (`--track phd\|kalpataru\|payments\|hybrid`) to generate the workspace + assets.<br>3. Load the target `BLUEPRINT.md` + starter packs, implement all phases, and pass Step 4 verification. |
| **`extend`** *(Add Module)* | Existing repo; add Easebuzz splits, runtime Mock/Beta/Prod switcher, `pt_sync`, `PaymentStatusPage`, dynamic forms, ONNX KYC, GL, CBT, etc. | Recon the repo's money type, auth model, and CSS tokens first; implement strictly in the project's existing idiom using the target Reference/Template pack (use `payments/` for any standalone payment integration). |
| **`redesign`** *(UI Upgrade)* | Match PhD `mwg-*` workbench UI or OnFees 2027 Cobalt/Green portal UI | Load `./phd/references/07-*` + `phd-ui-mwg-design-system-pack.md` OR `./kalpataru/references/05-*` + `dynamic-forms-and-onfees2027-ui-pack.md`; keep API contracts intact. |
| **`audit`** *(Review)* | Pre-launch security, payment, UI, or postmortem readiness check | Read-only unless asked to fix: run `scripts/onfees-audit.py`, sweep all 36 postmortems (`26` PhD + `10` Kalpataru + `12` Payment invariants), and return one severity-ranked (`HIGH`/`MEDIUM`/`LOW`) table citing `file:line`. |

---

## Step 2 — Sub-Blueprint Router & Resource Index

Load **only** the sub-blueprint(s) matching your active track:

### Track A: `onfees/phd/` — Multi-Tenant Enterprise, University, Hospital & SaaS ERP
- **Entry Blueprint (39 Subsystems, Domain Matrix & 7-Phase Plan):** [`./phd/BLUEPRINT.md`](./phd/BLUEPRINT.md)
- **References (`./phd/references/`):**
  [`01-tenancy-rbac`](./phd/references/01-foundation-tenancy-rbac-audit.md) · [`02-cycles-forms-scrutiny`](./phd/references/02-cycles-forms-scrutiny-bulk-import.md) · [`03-ledger-gl-banks`](./phd/references/03-double-entry-fees-gl-payments-banks.md) · [`04-workflows-cbt-portals`](./phd/references/04-workflows-quotas-cbt-magic-portals.md) · [`05-ui-i18n-manuals-pdf`](./phd/references/05-frontend-ui-i18n-manuals-chatbot-pdf.md) · [`06-mobile-devops-tests`](./phd/references/06-mobile-devops-testing-git.md) · [`07-phd-ui-mwg-patterns`](./phd/references/07-phd-ui-design-system-and-mwg-patterns.md) · [`08-dynamic-form-builder`](./phd/references/08-dynamic-form-builder-and-wizard-engine.md) · [`09-168-table-catalog`](./phd/references/09-complete-168-table-schema-and-deps-catalog.md) · **[`10-issues-and-fixes`](./phd/references/10-issues-and-fixes.md) *(26 Prod Postmortems)***
- **Starter Packs (`./phd/templates/`):**
  [`backend-core`](./phd/templates/backend-core-pack.md) · [`financial-ledger-gateway`](./phd/templates/financial-ledger-and-gateway-pack.md) · [`frontend-core-i18n`](./phd/templates/frontend-core-and-i18n-pack.md) · [`devops-docker-nginx`](./phd/templates/devops-docker-nginx-pack.md) · [`phd-ui-mwg-system`](./phd/templates/phd-ui-mwg-design-system-pack.md) · [`dynamic-form-builder`](./phd/templates/dynamic-form-builder-pack.md) · [`biometrics-parser-e2e`](./phd/templates/biometrics-question-parser-and-e2e-pack.md)

### Track B: `onfees/kalpataru/` — Public Registration, Event, Club & Split-Checkout Portal (`0001..0020`)
- **Entry Blueprint (28 Subsystems, Domain Matrix & 6-Phase Plan):** [`./kalpataru/BLUEPRINT.md`](./kalpataru/BLUEPRINT.md)
- **References (`./kalpataru/references/`):**
  [`01-auth-security-vault`](./kalpataru/references/01-architecture-auth-security-and-vault.md) · [`02-easebuzz-splits-gst-pt-sync`](./kalpataru/references/02-unified-payment-engine-easebuzz-splits-and-gst.md) · [`03-onnx-photo-kyc-dhash`](./kalpataru/references/03-offline-onnx-photo-kyc-dhash-and-child-id.md) · [`04-forms-family-phone`](./kalpataru/references/04-dynamic-forms-categories-family-phone-and-sequences.md) · [`05-onfees2027-ui-pdfs-xlsx`](./kalpataru/references/05-onfees-2027-ui-pdfs-qr-posters-and-exports.md) · **[`06-schema-and-postmortems`](./kalpataru/references/06-complete-schema-and-issues-fixes-postmortem.md) *(21 Tables `0001..0020` + 10 Prod Postmortems)***
- **Starter Packs & Bootstrap (`./kalpataru/templates/` & `scripts/`):**
  [`backend-auth-vault`](./kalpataru/templates/backend-auth-security-and-vault-pack.md) · [`easebuzz-split-fee-engine`](./kalpataru/templates/easebuzz-split-and-fee-engine-pack.md) · [`onnx-photo-kyc-dhash`](./kalpataru/templates/onnx-photo-kyc-and-dhash-pack.md) · [`forms-onfees2027-ui`](./kalpataru/templates/dynamic-forms-and-onfees2027-ui-pack.md) · [`pdf-qr-xlsx-exports`](./kalpataru/templates/pdf-receipts-qr-posters-and-exports-pack.md) · [`devops-docker-pytest`](./kalpataru/templates/devops-docker-nginx-and-testing-pack.md) · [`bootstrap-assets.py`](./kalpataru/scripts/bootstrap-assets.py)

### Track C: `onfees/payments/` — Dedicated Payment Gateway, Splits, Status Recovery & Double-Entry Ledger Master
- **Entry Blueprint (18 Payment Subsystems, State Machines, Hybrid Bridge & 6-Phase Plan):** [`./payments/BLUEPRINT.md`](./payments/BLUEPRINT.md)
- **References (`./payments/references/`):**
  [`01-pricing-gst-splits`](./payments/references/01-pricing-gst-and-split-settlement-engine.md) · [`02-gateway-runtime-callbacks`](./payments/references/02-gateway-protocol-runtime-switching-and-callbacks.md) · [`03-pt-suborders-locks-vault`](./payments/references/03-pt-suborders-concurrency-and-reconciliation.md) · [`04-erp-ledger-gl-refunds-banks`](./payments/references/04-enterprise-double-entry-ledger-gl-refunds-and-maker-checker.md) · **[`05-frontend-ops-testing`](./payments/references/05-frontend-checkout-status-admin-ops-and-testing.md) *(UI + 10 Test Gates + 12 Postmortems)***
- **Starter Packs (`./payments/templates/`):**
  [`backend-core-adapters-pt-sync`](./payments/templates/backend-payment-engine-complete-pack.md) · [`backend-orchestration-webhooks-tests`](./payments/templates/backend-orchestration-schemas-webhooks-and-tests-pack.md) · [`erp-ledger-waterfall-refunds-tally`](./payments/templates/erp-ledger-waterfall-refunds-and-tally-pack.md) · [`frontend-checkout-status-admin-ops`](./payments/templates/frontend-checkout-status-and-admin-ops-pack.md)

### Cross-Track Reference, CLI Scripts & Evals
- [`./references/critical-anti-patterns.md`](./references/critical-anti-patterns.md) — `Incorrect` vs `Correct` code blocks across Money, Gateway Key Isolation/SURL, Postgres RLS/Views, Locks, Async ORM, React 19/CSS, and PDFs
- [`./scripts/onfees-scaffold.py`](./scripts/onfees-scaffold.py) — 1-command full-stack workspace + asset scaffolder (`--track phd|kalpataru|payments|hybrid`)
- [`./scripts/onfees-audit.py`](./scripts/onfees-audit.py) — 18-gate static architectural, payment security, CSS, and money verifier
- [`./scripts/sync-global-skill.ps1`](./scripts/sync-global-skill.ps1) · [`./evals/evals.json`](./evals/evals.json)

---

## Step 3 — Build Blueprint Block & Hybrid Bridge

Emit once at the start of any `build` run:

```markdown
**OnFees Build Blueprint**
- **Track** · `phd` | `kalpataru` | `payments` | `hybrid` (<selected modules>)
- **Domain Map** · Scope: <Tenant/Event> · Cycle: <Batch/Window> · Actor: <User> · Ledger: <GL/Split>
- **Money & Gateway** · `Numeric(12,2)` GL Ledger | `BigInteger paise` + Easebuzz Option 4-B Splits (`18%` GST, Mock/Beta/Prod switcher, `pt_sync`)
- **Auth & Isolation** · Multi-actor RBAC + `FORCE RLS` | Public UUIDv4 + Admin `Argon2id` `HttpOnly`+CSRF
- **UI & PDF System** · PhD `mwg-*` Indigo/Slate + HarfBuzz `NotoSans*` | OnFees 2027 Cobalt/Green + `DejaVuSans`
```

**Hybrid Bridge (`phd` + `kalpataru` / `payments`):** Choose **one** `index.css` token sheet; convert `Numeric(12,2)` ↔ `paise` explicitly at the `payment_engine/` boundary (`int((rupees * Decimal(100)).to_integral_exact())`), stamp `FeesTransaction.source_event_key = f"eb:{txnid}:{easepayid}"` for idempotent GL capture posting; pair browser MediaPipe framing (`phd`) with server ONNX + `dHash` deduplication (`kalpataru`) when both live camera UX and cross-user fraud prevention are needed.

---

## Step 4 — Mandatory Verification Gate

1. **Static 18-Gate Audit:** `python ~/.gemini/config/skills/onfees/scripts/onfees-audit.py <project_dir> --track <track>` → **`0 FAIL`**.
2. **Database & API Boot:** Run migrations + idempotent seed; verify `GET /health` returns `200`.
3. **Automated Test Suite:** Run `pytest` (asserting tenant/CSRF isolation, exact paise/GL invariants, Beta/Prod key isolation, `surl`/`furl` cryptographic verification, and concurrent webhook + `/verify` single-receipt idempotency).
4. **Production Frontend Bundle:** Run `npm run build` (`tsc -b && vite build` → `0` errors) and verify against [`10-issues-and-fixes.md`](./phd/references/10-issues-and-fixes.md), [`06-complete-schema-and-issues-fixes-postmortem.md`](./kalpataru/references/06-complete-schema-and-issues-fixes-postmortem.md), and [`05-frontend-checkout-status-admin-ops-and-testing.md`](./payments/references/05-frontend-checkout-status-admin-ops-and-testing.md).
