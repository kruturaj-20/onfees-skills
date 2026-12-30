# OnFees PhD ERP Blueprint — Complete Application & Rapid ERP Construction Kit

> **Navigation:** Back to [Master OnFees Router (`../SKILL.md`)](../SKILL.md) — Sub-blueprint entry document for the **Ph.D. Research Management ERP (`onfees/phd/`)** architecture, light-portal `mwg-*` UI system, 39 reusable subsystems, 7 drop-in starter packs, and production postmortem guardrails.

This blueprint captures **100% of the architecture, libraries, database schemas, security/RLS policies, financial double-entry triggers, workflow engines, AI/WASM biometrics, bilingual i18n, PDF/QR generators, mobile app, DevOps infrastructure, and production bug-fix postmortems** built in the **OnFees Ph.D. Research Management System (PRPMS)**—47 FastAPI routers, 36 SQLAlchemy model files (**168 PostgreSQL tables**), 73 backend services, 60+ React 19 workbenches (`37+` shared components + `12` Recharts modules), 58 Flutter Dart files (`19` mobile modules), and `62` Pytest + `25` Playwright E2E suites—along with **7 drop-in starter code packs** so you can build **any new application fast** in a clean folder without needing access to the original repo.

---

## 1. Exact Production Tech Stack ("What We Use & Why")

### Backend (`/backend`)
| Layer | Packages / Tools Used | Why & How We Use It |
| :--- | :--- | :--- |
| **API & Async Runtime** | `Python 3.11–3.14`, `fastapi`, `uvicorn[standard]`, `python-multipart` | High-throughput modular monolith; domain routers in `routers/*.py`, pure business rules in `services/*_rules.py`, orchestration in `services/*_service.py`. |
| **Database & ORM** | `PostgreSQL 17`, `sqlalchemy[asyncio]`, `asyncpg`, `psycopg2-binary`, `alembic` | Async `AsyncSession` (`asyncpg` runtime), `FORCE ROW LEVEL SECURITY` session GUCs + explicit `institute_id` scoping, `NULLS NOT DISTINCT` partial indexes, and `JSONB` for dynamic schemas. |
| **Validation & Config** | `pydantic` (v2), `pydantic-settings`, `email-validator`, `python-dotenv` | Strict typed schemas, 3-tier tenant policy config (`PhdFlowConfig`), and `dev` / `beta` / `prod` / `test` `Settings`. |
| **Auth & Security** | `bcrypt` (direct, Python 3.13+ safe), `pyjwt` (`HS256`), `secrets.token_hex(32)` | Multi-actor JWTs (`staff`, `guide`, `candidate`, `referee`), 3-way login (`username` / `email` / `10-digit mobile`), central `SYSTEM_PERMISSION_REGISTRY` + row-level scopes + delegated sub-admins, and single-use magic links. |
| **PDF, DOCX & Excel** | `reportlab`, `uharfbuzz`, `pypdf`, `python-docx`, `openpyxl`, `pillow` | HarfBuzz-shaped Unicode PDFs (`NotoSans` + `NotoSansDevanagari`), QR-verifiable outward letters, `pypdf` metadata sanitizer & watermarks, DOCX/PDF exam papers, and styled `.xlsx` bulk imports/exports. |
| **Comms, HTTP & Tests** | `smtplib` + mock `deque` outbox, `httpx`, `pytest`, `pytest-asyncio` | Zero-dependency mock/SMTP email switcher, HMAC-verified webhooks, and session-loop async Pytest suites against a `_test`-guarded Postgres DB. |

### Frontend (`/frontend`)
| Layer | Packages / Tools Used | Why & How We Use It |
| :--- | :--- | :--- |
| **Core SPA & Build** | `React 19`, `TypeScript`, `Vite`, Universal `#hash` + `prpms:navigate` Router | Role-isolated workbenches, `normalizeSafeView` cross-role alias routing, `15m` idle auto-logout, global `ActiveCycleContext`, and relative `""` API routing behind Nginx. |
| **Styling & Primitives** | `Tailwind CSS v4` (`@tailwindcss/vite`), `@radix-ui/react-dialog`, `@radix-ui/react-slot`, `vaul`, `class-variance-authority`, `clsx`, `tailwind-merge` | Crisp `#f8fafc` light-portal aesthetic (`15.5px` base, `14px` inputs/tables, `:lang(mr)` rhythm, container-query tables, accessible `aria-selected` underline tabs, slide-over drawers & top-layer `<dialog>`). |
| **State, Charts & Motion** | `@tanstack/react-query` (v5), `recharts`, `lucide-react`, `framer-motion` | Tenant/cycle-keyed cached queries (zero fake-`0` flashing), Lakh/Crore `inrShort` executive charts, icons, and smooth transitions. |
| **Browser Biometric AI** | `@mediapipe/tasks-vision` (self-hosted `/public/mediapipe/wasm` + `.tflite`/`.task`) | Zero-API-cost client-side photo & signature verification (`FaceLandmarker`, `FaceDetector`, `HandLandmarker`, `ObjectDetector`, `ImageSegmenter`). |
| **Bilingual i18n Engine** | `i18next`, `react-i18next` + custom `WholeSiteTranslator.tsx` | `WeakMap` + `MutationObserver` text-node & attribute synchronizer translating 100% of UI chrome without DOM wrappers (zero React `removeChild` crashes) + runtime DB translation overrides. |
| **Accessibility & E2E** | Custom `useAccessibleFormValidation.ts`, `@playwright/test` | WCAG 2.2 `:user-invalid` + polite live-region screen-reader announcer, plus Playwright smoke, sidebar, and full money-path E2E suites. |

### Companion Mobile (`/mobile`) & Infrastructure
- **Mobile:** `Flutter 3`, `flutter_riverpod`, `go_router`, `dio`, `flutter_secure_storage`, `google_fonts`, `flutter_svg`, `pdf`, `printing` + 3-tier server-driven `MobileScreenConfig` (`dynamic_shell`).
- **Infra:** `Docker` (`python:3.13-slim` + multi-stage `node:22-alpine` → `nginx:alpine` + `postgres:17-alpine`), `docker-compose.{dev,beta,prod}.yml` (`127.0.0.1` port binding in beta, named upload volumes), and `Nginx` TLS 1.3 reverse proxy.

---

## 2. Drop-In Copy-Paste Starter Template Packs

When building a **new application in an empty workspace**, load these ready-to-paste code packs first:
- **[Template Pack A — Backend Core, Security, `FORCE RLS`, Rate Limit & Pytest Harness](./templates/backend-core-pack.md)**
- **[Template Pack B — Append-Only Ledger SQL Trigger, Gap-Free Receipts, Gateway ABC & HarfBuzz PDFs](./templates/financial-ledger-and-gateway-pack.md)**
- **[Template Pack C — Frontend Core, `WholeSiteTranslator`, INR/Numeric/422 Helpers & Tailwind v4 CSS](./templates/frontend-core-and-i18n-pack.md)**
- **[Template Pack D — Dockerfiles, SPA Nginx, Localhost-Bound Compose & Host TLS Reverse Proxy](./templates/devops-docker-nginx-pack.md)**
- **[Template Pack E — Complete PhD UI & Modern Web Guidance (`mwg-*`) CSS + React Workbench Shells](./templates/phd-ui-mwg-design-system-pack.md)**
- **[Template Pack F — 7-Table No-Code Dynamic Form Builder, Deep Clone, Validator & React Field Renderer](./templates/dynamic-form-builder-pack.md)**
- **[Template Pack G — MediaPipe 3D Pose/Sharpness/Signature Math, `.docx` MCQ Parser, Shodhganga Similarity & E2E Malware Buffers](./templates/biometrics-question-parser-and-e2e-pack.md)**

---

## 3. Complete 39-Subsystem Catalog (Everything Built in PhD)

Read the linked reference blueprint when implementing or adapting any capability:

| # | Subsystem Built in PhD | Reusable Purpose in Any Application | Reference |
| :--- | :--- | :--- | :--- |
| **1** | **Dual-Layer Multi-Tenancy + `FORCE RLS`** | SaaS Orgs, Campuses, Hospitals, Franchises, Branches | [Ref 01](./references/01-foundation-tenancy-rbac-audit.md) |
| **2** | **`<500ms` Idempotent Tenant Bootstrapper** | Auto-seed roles, CoA, sessions, masters & draft form on signup | [Ref 01](./references/01-foundation-tenancy-rbac-audit.md) |
| **3** | **3-Way Login, Portal Guard & OTP Recovery** | Login via username/email/10-digit mobile, suspended-org lock, recovery | [Ref 01](./references/01-foundation-tenancy-rbac-audit.md) |
| **4** | **Super Admin Login Audit & Recovery Desk** | Session history, secondary-email lookup, account unlock & support | [Ref 01](./references/01-foundation-tenancy-rbac-audit.md) |
| **5** | **Code-First Permission Registry & Coverage** | Auto-synced RBAC, `is_high_risk` flags, startup route coverage check | [Ref 01](./references/01-foundation-tenancy-rbac-audit.md) |
| **6** | **Row-Level Staff Scopes & Delegated Admins** | Restrict staff by dept/branch/committee; delegated sub-admins | [Ref 01](./references/01-foundation-tenancy-rbac-audit.md) |
| **7** | **3-Tier Tenant Policy & Hub Attention Config** | Per-tenant configurable rules, thresholds & dashboard attention cards | [Ref 01](./references/01-foundation-tenancy-rbac-audit.md) |
| **8** | **Employee Directory (`EMP-0001`) & Committees** | Staff onboarding, auto-credentials, multi-role boards/committees | [Ref 01](./references/01-foundation-tenancy-rbac-audit.md) |
| **9** | **`AuditMixin`, Audit Trail & PG Rate Limiter** | Soft deletes, actor/IP/before-after logs, multi-worker `rate_limit_buckets` | [Ref 01](./references/01-foundation-tenancy-rbac-audit.md) |
| **10** | **Operational Cycles & Global Navbar Switcher** | Fiscal Years, Batches, Recruiting Waves, Procurement Rounds | [Ref 02](./references/02-cycles-forms-scrutiny-bulk-import.md) |
| **11** | **URL-Safe Base64 Public Portal & Countdowns** | Branded per-tenant public landing pages with privacy & live deadlines | [Ref 02](./references/02-cycles-forms-scrutiny-bulk-import.md) |
| **12** | **No-Code 7-Table Dynamic Form Builder & Wizard** | Multi-route forms, JSONB fields, grading matrix, 3-mode fee gate, clone & 4-theme Specimen PDF | [Ref 08](./references/08-dynamic-form-builder-and-wizard-engine.md) |
| **13** | **Versioned Bilingual Statutory Undertakings** | XSS-sanitized legal terms (`en`/`mr`) with immutable `version_no + 1` | [Ref 02](./references/02-cycles-forms-scrutiny-bulk-import.md) |
| **14** | **MediaPipe Browser Face & Sign Biometrics** | Offline WASM pose, blink, sharpness, background & object blocker | [Ref 02](./references/02-cycles-forms-scrutiny-bulk-import.md) |
| **15** | **Backend Document AI & OCR Cross-Verifier** | `pypdf`/`Pillow` blur check, doc auto-classifier & profile mismatch alerts | [Ref 02](./references/02-cycles-forms-scrutiny-bulk-import.md) |
| **16** | **Scrutiny Desk & Tab-Granular Edit-Unlock** | KYC/dossier review, university scrutiny sheet PDF & audited unlock log | [Ref 02](./references/02-cycles-forms-scrutiny-bulk-import.md) |
| **17** | **Controlled `.xlsx` Bulk Import Engine** | Styled `openpyxl` templates, dry-run preview validator & `ImportBatch` | [Ref 02](./references/02-cycles-forms-scrutiny-bulk-import.md) |
| **18** | **Append-Only Double-Entry Fee Ledger** | Wallet, snapshot items, `prevent_fees_ledger_mutation` trigger, idempotency | [Ref 03](./references/03-double-entry-fees-gl-payments-banks.md) |
| **19** | **Swappable Gateway, Webhooks & Gap-Free `RCP/`** | HMAC-signed mock/live checkout, webhook dedupe, locked receipt counters | [Ref 03](./references/03-double-entry-fees-gl-payments-banks.md) |
| **20** | **Counter Desk, Maker-Checker & Late-Fee Cron** | Cash/NEFT collection, self-approve-blocked waivers/refunds, daily late fees | [Ref 03](./references/03-double-entry-fees-gl-payments-banks.md) |
| **21** | **Fee Portal Parity (Groups, Misc, Advances)** | Fee groups, invoices, opening balances, advances, misc challans, batches | [Ref 03](./references/03-double-entry-fees-gl-payments-banks.md) |
| **22** | **Post-Admission Fellowships & Excess Carry** | Grant schemes, GL-stamped waivers, excess carry-forward/refund, alerts | [Ref 03](./references/03-double-entry-fees-gl-payments-banks.md) |
| **23** | **Chart of Accounts (GL), Period Lock & Banks** | Versioned GL stamping, Tally/CSV export, Super Admin bank routing queue | [Ref 03](./references/03-double-entry-fees-gl-payments-banks.md) |
| **24** | **Milestone Stage-Gating & Overrides** | Cumulative financial/academic barrier checks (`HOLD` / `OVERRIDE_CLEAR`) | [Ref 03](./references/03-double-entry-fees-gl-payments-banks.md) |
| **25** | **Multi-Pathway Routing & Quota Waterfall** | Parallel user tracks (Route A/B), rank capacity caps & roster waterfall | [Ref 04](./references/04-workflows-quotas-cbt-magic-portals.md) |
| **26** | **Online CBT Terminal & DOCX/PDF Paper Engine** | Synced timer, 4-state palette, tab-blur anti-cheat, `.docx` parser/builder | [Ref 04](./references/04-workflows-quotas-cbt-magic-portals.md) |
| **27** | **Multi-Stage Approval Desks & Time Clocks** | `<stage>_rules.py` + `service.py`, 180-day/90-day gates, similarity search | [Ref 04](./references/04-workflows-quotas-cbt-magic-portals.md) |
| **28** | **Dual-Ready Chat (`POLLING`/`SSE`) & Work Logs** | `O(1)` delta polling + dormant `pg_notify` SSE, 5MB files, 180-day cert | [Ref 04](./references/04-workflows-quotas-cbt-magic-portals.md) |
| **29** | **360° Funnel Tracker & Slide-Over Dossier** | Reverse-precedence stage funnel, profile drawer & printable 360° PDF | [Ref 04](./references/04-workflows-quotas-cbt-magic-portals.md) |
| **30** | **Double-Blind Magic-Link External Portal** | `token_hex(32)` links, `pypdf` metadata stripper, watermarked joint PDF | [Ref 04](./references/04-workflows-quotas-cbt-magic-portals.md) |
| **31** | **Swappable Mock/SMTP Email & Alert Center** | Bounded `deque` test outbox + async STARTTLS SMTP + `SystemNotification` | [Ref 04](./references/04-workflows-quotas-cbt-magic-portals.md) |
| **32** | **Customizable 3-Tier Admin Sidebar & UX Utils** | Drag-drop reorder/pin, collapsed flyouts, INR/422/WCAG form helpers | [Ref 05](./references/05-frontend-ui-i18n-manuals-chatbot-pdf.md) |
| **33** | **React-Safe `WholeSiteTranslator` + Overrides** | Zero-DOM-wrap bilingual UI + admin DB translation overrides + `check:i18n` | [Ref 05](./references/05-frontend-ui-i18n-manuals-chatbot-pdf.md) |
| **34** | **HarfBuzz Bilingual PDFs, QR Verify & 5-Exports** | `shapable=True` Devanagari PDFs, `/verify/:token` QR page, 5 open exports | [Ref 05](./references/05-frontend-ui-i18n-manuals-chatbot-pdf.md) |
| **35** | **Coverage-Checked Manuals & Grounded Chatbot** | Auto-audited screen manuals + PII-redacted live-DB-grounded FAQ assistant | [Ref 05](./references/05-frontend-ui-i18n-manuals-chatbot-pdf.md) |
| **36** | **Flutter `dynamic_shell`, Docker/Nginx & Tests** | Server-driven mobile tabs, dev/beta/prod stacks, Pytest + Playwright | [Ref 06](./references/06-mobile-devops-testing-git.md) |
| **37** | **PhD Light-Portal UI & `mwg-*` Design System** | Subgrid cards, split-studio rails, `@container` sticky/stacked tables, `[popover]` menus, `<dialog>` dossier drawers, `:switch` & `ChartCard` | [Ref 07](./references/07-phd-ui-design-system-and-mwg-patterns.md) |
| **38** | **Complete 168-Table Schema & `deps.py` Catalog** | Every table across all 36 model files, `Student` vs `PhDStudent` split, `[NO AuditMixin]` ledgers & 5-step `PermissionChecker` | [Ref 09](./references/09-complete-168-table-schema-and-deps-catalog.md) |
| **39** | **Real Production Issues, Bugs & Fixes Postmortem** | 24 battle-tested bug postmortems across RLS/tenancy, RBAC/OTP, React 19 i18n/`mwg-*`, fee ledgers/stage-gates, HarfBuzz PDFs & Flutter `dynamic_shell` | [Ref 10](./references/10-issues-and-fixes.md) |

---

## 4. Cross-Domain Translation Matrix (Reuse for Any Application)

Before writing code for a new domain, translate PRPMS entities using this table:

| PRPMS Primitive | School / University ERP | Hospital / Clinic ERP | HR, ATS & Payroll ERP | Procurement / Grant ERP | B2B SaaS Platform |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `Institute` | Campus / College / School | Hospital / Clinic Branch | Company / Subsidiary | Ministry / Buyer Org | Customer Workspace |
| `AdmissionCycle` | Academic Year / Intake | Fiscal Year / Camp | Hiring Quarter / Appraisal | Tender / Grant Cycle | Billing Period |
| `Candidate` → `Student` | Applicant → Student | Walk-In → Registered Patient | Candidate → Employee | Bidder → Approved Vendor | Trial Lead → Account |
| `Guide` (+ `8/6/4` Quota) | Class Advisor / Mentor | Attending Doctor (Bed/OPD cap) | Hiring Manager / Reviewer | Case Officer / Evaluator | CSM / Account Owner |
| `FormConfig` + `Scrutiny` | Admission Form + Doc Check | Intake History + Insurance KYC | Job App + BGV Verification | RFP Bid + Compliance Check | KYB Onboarding Flow |
| `FeesTransaction` + `GL` | Tuition, Hostel, Exam Fees | OPD/IPD Billing, Insurance, TPA | Reimbursements, Loans, Payroll | EMD Deposit, Milestones, TDS | Invoices, Credits, Refunds |
| `CBT` + `QuestionPaper` | Entrance / Semester Exams | Medical / Staff Assessments | Technical Screening Tests | Vendor Qualification Quiz | Certification Portal |
| `Referee` Magic Portal | External Paper Moderator | Second-Opinion Specialist | External Interviewer / Ref Check | Blind Technical Bid Scorer | External Auditor / Guest |

---

## 5. 7-Phase Rapid Execution Sequence

1. **Scaffold Core & Tenancy:** Drop in [Template Pack A](./templates/backend-core-pack.md), [Template Pack C](./templates/frontend-core-and-i18n-pack.md), and [Template Pack D](./templates/devops-docker-nginx-pack.md). Wire `SYSTEM_PERMISSION_REGISTRY`, `apply_rls_context`, and `bootstrap_new_institute()`.
2. **Masters, Cycles & Bulk Import:** Create domain hierarchy masters + `ActiveCycleContext` + `ControlledBulkImportModal` (`openpyxl` template + preview + commit).
3. **Public Portal, Dynamic Forms & Scrutiny:** Drop in [Template Pack F](./templates/dynamic-form-builder-pack.md) + [Ref 08](./references/08-dynamic-form-builder-and-wizard-engine.md) (7-table Form Builder, deep clone, 3-mode fee gate, 4-theme Specimen PDF, multi-step wizard), URL-safe Base64 public portal, versioned Undertakings, MediaPipe biometrics / Document AI, and tab-granular Edit-Unlock.
4. **Financial Ledger, GL & Stage Gates:** Drop in [Template Pack B](./templates/financial-ledger-and-gateway-pack.md). Wire snapshot billing, HMAC gateway, gap-free receipts, maker-checker waivers/refunds, Bank Routing Approvals, and `stage_gating_service`.
5. **Domain Workflows, Quotas, Chat & Portals:** Build `<stage>_rules.py` + `<stage>_service.py` desks, capacity/waterfall engines, dual-ready Polling/SSE threads, 360° Funnel Tracker, and `token_hex(32)` external magic-link portals.
6. **PhD UI Design System, Bilingual i18n, PDFs & Manuals:** Apply [Ref 07](./references/07-phd-ui-design-system-and-mwg-patterns.md) + [Template Pack E](./templates/phd-ui-mwg-design-system-pack.md) (`w-80`/`w-20` 3-tier drag-drop sidebar, sticky glass topbar, subgrid cards, `@container` sticky-to-card tables, `[popover]` menus, `<dialog>` slide-over drawers, `WholeSiteTranslator`, HarfBuzz `NotoSans*` QR-verifiable PDFs, 5-format exports, `UserManualsHub`, and grounded `RoleChatbotWidget`).
7. **Mobile & 4-Pillar Verification:** Connect Flutter `dynamic_shell` if mobile is needed; run UP/DOWN migration tests, cross-tenant RLS isolation tests, maker-checker money tests, and Playwright E2E smoke specs, cross-checking every layer against [Ref 10 — Real Production Issues, Bugs & Fixes Postmortem](./references/10-issues-and-fixes.md).

---

## 6. Hard Non-Negotiable Invariants

1. **Zero Unscoped Queries & `FORCE RLS`:** Filter every tenant query by `institute_id` AND enable `FORCE ROW LEVEL SECURITY` on tenant tables. Never flash fake `0` KPIs when `isSuperAdmin && !selectedInstituteId`.
2. **Immutable Double-Entry Money:** Never `UPDATE`/`DELETE` `fees_transactions` (enforced by `prevent_fees_ledger_mutation` trigger), never accept client-side amounts, preserve leading zeros on bank account strings, and block self-approval on maker-checker adjustments.
3. **Soft Deletes & Versioned Legal Records:** Business tables inherit `AuditMixin` (`is_deleted == False`); legal undertakings and fee structures publish new versions rather than mutating historical records.
4. **Clean UX, Accessibility & IST Time:** Store UTC `DateTime(timezone=True)`, render canonical local time (`DD MMM YYYY, hh:mm A IST`), format FastAPI 422 errors via `formatApiErrorDetail`, and keep `14px` legible controls inside scrollable flex bodies (`flex-1 min-h-0 overflow-y-auto`).

---

## 7. Production Postmortem & Bug-Prevention Checklist

Before shipping or debugging multi-tenant queries, auth/OTP flows, bilingual React 19 screens, fee ledgers/stage-gates, Devanagari PDFs, or Flutter `dynamic_shell` builds, consult **[Ref 10 — Real Production Issues, Bugs & Fixes Postmortem](./references/10-issues-and-fixes.md)**.
