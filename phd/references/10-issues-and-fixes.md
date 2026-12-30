# Reference 10 — Real Production Issues, Bugs & Fixes Postmortem

> **Navigation & Related Packs:** Back to [PhD Blueprint (`../BLUEPRINT.md`)](../BLUEPRINT.md) · Cross-check starter implementations in [Template Pack A — Backend Core](./../templates/backend-core-pack.md), [Template Pack B — Ledger & Gateway](./../templates/financial-ledger-and-gateway-pack.md), [Template Pack C — Frontend & i18n](./../templates/frontend-core-and-i18n-pack.md), and [Template Pack E — PhD UI & `mwg-*`](./../templates/phd-ui-mwg-design-system-pack.md).

Every entry below documents a **real production or staging failure encountered and fixed in `onfees-phd`**, structured strictly as **Symptom / What Broke** → **Root Cause** → **Exact Fix / Prevention Rule** so new applications never repeat these defects.

---

## 1. Multi-Tenancy, RLS & Orphan Provisioning Traps

1. **`ENABLE` Without `FORCE ROW LEVEL SECURITY` & Pooled Connection GUC Bleed (`core/rls.py`, `core/migrations_rls.py`)**
   - **Symptom / What Broke:** PostgreSQL queries returned cross-tenant rows despite `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, or an `asyncpg` pooled connection reused a previous request's `app.current_institute_id` / `app.bypass_rls`.
   - **Root Cause:** PostgreSQL exempts the table-owner role (which the app connects as) unless `FORCE ROW LEVEL SECURITY` is set, and `set_config(..., false)` persists across transactions on pooled connections.
   - **Exact Fix / Prevention Rule:** Run **both** `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` on every tenant table (`migrations_rls.py`), and set `app.rls_enabled`, `app.bypass_rls`, and `app.current_institute_id` exclusively with transaction-local `set_config(key, val, true)` inside `apply_rls_context()` (`core/rls.py`).

2. **Orphan `Institute` Created on Admin Email Conflict Mid-Bootstrap (`8a0a867` — `routers/institutes.py`, `SuperAdminDashboardPage.tsx`)**
   - **Symptom / What Broke:** Provisioning a new institute failed halfway when `contact_person_email` already existed in `users` (or on a soft-deleted `Institute`), leaving an active `Institute` with zero admin login and blocking retries on `institutes.code`.
   - **Root Cause:** `create_institute` filtered `Institute.is_deleted == False` (ignoring absolute DB unique indexes on soft-deleted rows) and called intermediate `await db.commit()` after inserting `Institute` and `UserType` before creating `User`.
   - **Exact Fix / Prevention Rule:** Pre-check `func.lower(email)` across **all** `Institute` and `User` rows (including `is_deleted == True`), stage `Institute` + `UserType` + `UserTypePermission` + `User` + `bootstrap_new_institute()` via `await db.flush()` inside one `try / except IntegrityError: await db.rollback()` block with a single final `commit()`, and parse FastAPI string/array errors via `readApiErrorMessage` / `formatApiErrorDetail`.

3. **Hardcoded Primary-Campus Fallbacks & Child-Entity IDOR (`1f69e58` — `core/deps.py`, `routers/form_builder.py`, `services/institute_bootstrap.py`)**
   - **Symptom / What Broke:** Newly created campuses saw KBCNMU's forms, cycles, or masters, and child endpoints (`/sections/{id}`, `/fields/{id}`) allowed cross-tenant edits if a foreign UUID was guessed.
   - **Root Cause:** Legacy queries fell back to `code == "KBCNMU"` or first-row lookups, and child-table mutations loaded rows by child PK without checking parent `form_config.institute_id`.
   - **Exact Fix / Prevention Rule:** Resolve scope via `resolve_institute_scope` / `require_institute_scope`, validate parent ownership with `ensure_in_scope(scope, parent.institute_id)` (**raising `404 Not Found`, never `403`**, to block UUID enumeration), backfill `institute_id` + per-campus unique constraints (`migrations_tenant_isolation.py`), and seed isolated masters/CoA/forms in `bootstrap_new_institute()`.

4. **Super Admin Unscoped `0` KPI Flash & Fee Desk Null-Scope Gate Crash (`324fe72`, `7db3ba2` — `routers/fee_desk.py`, `ChartCard.tsx`)**
   - **Symptom / What Broke:** Super Admin dashboards flashed fake `₹0` / `0` KPIs before an institute was chosen, while `desk_account_detail` failed gate checks when Super Admin opened a scholar account from global search (`institute_id=None`).
   - **Root Cause:** UI components rendered numeric `0` defaults during unscoped/loading states, and `desk_account_detail` passed caller scope `inst` (`None`) instead of `account.institute_id` into `FeeClearanceService.check()`.
   - **Exact Fix / Prevention Rule:** Render skeletons or an institute-picker prompt whenever `isLoading || (isSuperAdmin && !selectedInstituteId)` (`ChartCard.tsx`), include `selectedInstituteId` + `activeCycleId` in TanStack Query keys, and once an entity row is loaded (`account`), pass `account.institute_id` into downstream service checks.

5. **Unscoped Role User Lists & Staff Role-Institution Mismatches (`27e56d2` — `routers/users.py`, `routers/rbac.py`, `AccessControlPage.tsx`)**
   - **Symptom / What Broke:** `GET /rbac/user-types/{id}/users` leaked users across tenants, and non-`SUPER_ADMIN` staff accounts could be created or transferred with `institute_id = NULL` or mismatched against a tenant-specific `UserType.institute_id`.
   - **Root Cause:** `create_user` treated `req.institute_id` as optional when called by `SUPER_ADMIN`, and `get_role_users` omitted `resolve_institute_scope`.
   - **Exact Fix / Prevention Rule:** Enforce non-null `target_institute_id` matching `target_role.institute_id` for all non-`SUPER_ADMIN` staff in `create_user` and `PUT /users/{id}/institute`, and filter `get_role_users` through `resolve_institute_scope(db, current_user, institute_id)`.

---

## 2. Authentication, RBAC & Multi-Actor Sync Bugs

1. **Historical Duplicate Mobile Numbers Locking Out Active Users (`.scalars().first()` Trap — `routers/auth.py`)**
   - **Symptom / What Broke:** Candidates or Guides logging in with a valid 10-digit mobile number and password received `401 Invalid credentials` whenever an older/migrated row shared the same phone number.
   - **Root Cause:** `select(Candidate).where(...)` called `.scalars().first()`, running `verify_password()` only on the first row returned by PostgreSQL.
   - **Exact Fix / Prevention Rule:** Fetch `.scalars().all()` on multi-identifier login queries (`routers/auth.py`) and loop `verify_password(req.password, row.password_hash)` across every active match until one succeeds.

2. **OTP Payload Key Drift, `+91`/`0` Mobile Paste Truncation & Missing `candidate_id` (`b650f88`, `27e56d2` — `routers/auth.py`, `CandidateRegisterPage.tsx`)**
   - **Symptom / What Broke:** Mobile OTP verification failed with `400`/`422` across clients; pasting or autofilling `+91 9876543210` / `09876543210` chopped off the final digits (`9198765432`); post-registration wizard calls lacked `candidate_id`.
   - **Root Cause:** Clients sent either `otp` or `otp_code` to `VerifyOtpLoginRequest`; `<input maxLength={10}>` truncated pasted strings at the browser level before `onChange` could strip `+91`/`0`; `register_candidate` omitted `candidate_id` in `TokenResponse`.
   - **Exact Fix / Prevention Rule:** Accept both `otp` and `otp_code` in `VerifyOtpLoginRequest`, omit HTML `maxLength={10}` on phone inputs so `onChange` strips non-digits then strips leading `91` (12 chars) or `0` (11 chars) before `.slice(0, 10)` (`normalize_mobile_10`), and always return `candidate_id` in `TokenResponse`.

3. **Cross-Portal Login Bleed, Staff ↔ Guide Desync & `supervisor_id` Attribute Crash (`3d2a6e2`, `2e09a9c` — `routers/auth.py`, `routers/mobile.py`, `AuthContext.tsx`)**
   - **Symptom / What Broke:** Candidate credentials succeeded on the Admin login portal; HoDs/Deans acting as Guides lost Guide menus or had desynced passwords; candidate profile & QR verification crashed with `AttributeError: 'PhDStudent' object has no attribute 'supervisor_id'`.
   - **Root Cause:** `/auth/login` lacked a portal check; `User` and `Guide` stored separate credentials/menus; `PhDStudent` defines `guide_id` / `co_guide_id` rather than `supervisor_id`.
   - **Exact Fix / Prevention Rule:** Require `portal: Literal["admin", "student"]` enforced by `_assert_portal_allows()` (`403`), purge `onfees_cand_token` on `onfees_token` login in `AuthContext.tsx`, merge `GUIDE_*` modules in `GET /auth/me` + sync `User.hashed_password` ↔ `Guide.password_hash`, and query `PhDStudent.guide_id` (with active `GuideAllocation` fallback).

4. **High-Risk Modules Inheriting Legacy Umbrella Permissions (`core/deps.py`, `core/permission_registry.py`, `AuthContext.tsx`)**
   - **Symptom / What Broke:** Staff with broad legacy umbrella grants (`STAFF`, `ADMIN`, `FEES`) gained unintended access to Examiner Confidentiality, Bank Accounts, GL Period Close, or RBAC setup.
   - **Root Cause:** Step-5 umbrella inheritance in `PermissionChecker` granted child access whenever the parent umbrella module had permission.
   - **Exact Fix / Prevention Rule:** Flag all 11 sensitive modules `is_high_risk=True` (`HIGH_RISK_MODULES` in `deps.py` & `AuthContext.tsx`) and skip Step-5 umbrella fallback whenever `module.is_high_risk == True`, requiring an explicit role or per-user grant.

5. **Startup Migration Ordering & Soft-Deleted `uq_user_type_module` Collisions (`4688408`, `b650f88` — `main.py`, `core/permission_registry.py`, `models/__init__.py`)**
   - **Symptom / What Broke:** Existing PostgreSQL deployments crashed at boot with `UndefinedColumnError: admission_cycles.form_config_id` or `UniqueViolationError: uq_user_type_module` during `sync_permission_registry()`.
   - **Root Cause:** `run_form_fee_migrations()` was missing from `on_startup()`; `sync_permission_registry` filtered `UserTypePermission.is_deleted == False` (attempting duplicate `INSERT`s over soft-deleted rows) and lacked a `continue` after seeding `INSTITUTE_ADMIN`.
   - **Exact Fix / Prevention Rule:** Import all 34 ORM modules in `models/__init__.py`, run additive SQL migrations (`migrate_up()`, `run_form_fee_migrations()`) in `main.py` strictly before `seed_data()` + `sync_permission_registry()` + `validate_api_registry_coverage(app) == []`, and load **all** rows (reviving `ep.is_deleted = False` in-place + `continue` on `INSTITUTE_ADMIN`) whenever a unique constraint spans soft-deleted records.

---

## 3. Frontend React 19, Bilingual i18n (`WholeSiteTranslator`) & `mwg-*` UI Pitfalls

1. **React 19 `NotFoundError: removeChild` Crash from DOM-Wrapping Translators (`src/i18n/WholeSiteTranslator.tsx`)**
   - **Symptom / What Broke:** Toggling `EN | मराठी` across dynamic conditional views crashed React 19 with `Failed to execute 'removeChild' on 'Node': The node to be removed is not a child of this node`.
   - **Root Cause:** Wrapping text nodes inside `<span>` or `<font>` elements detaches React Fiber's direct parent-child references during DOM reconciliation.
   - **Exact Fix / Prevention Rule:** Never insert DOM wrapper tags—track `WeakMap<Text, { original: string; lastApplied: string }>` in `WholeSiteTranslator.tsx`, mutate `Text.data` and attributes (`placeholder`, `title`, `aria-label`, `data-col-label`) **in place** via a `requestAnimationFrame`-batched `MutationObserver`, guard IME composition (`isComposing || keyCode === 229`), and skip `<option>` tags without an explicit `value` attribute.

2. **Untouched Forms Turning Red on Mount (`:invalid` vs `:user-invalid` — `src/index.css`, `useAccessibleFormValidation.ts`)**
   - **Symptom / What Broke:** Opening any form or modal with `required` inputs immediately highlighted empty fields with red error borders before user interaction.
   - **Root Cause:** CSS `:invalid` matches empty `required` controls at initial render.
   - **Exact Fix / Prevention Rule:** Style `:user-invalid` (plus `.user-invalid-fallback` and `.mwg-field-card:has(:user-invalid)` in `index.css`) paired with `useAccessibleFormValidation.ts` polite `aria-live` announcements so errors show only after blur or submit.

3. **Devanagari *Shirorekha* Clipping & Micro-Text Illegibility (`src/index.css`)**
   - **Symptom / What Broke:** Marathi labels clipped top *matras* / *shirorekha* bars (`ो`, `ै`, `ं`) inside tight headers/badges, and `9px–10px` utility classes became unreadable.
   - **Root Cause:** Latin `line-height: 1.2–1.35` clips Indic ascenders/descenders, and Tailwind micro-classes bypassed minimum legibility floors.
   - **Exact Fix / Prevention Rule:** Enforce `html:lang(mr) body { line-height: 1.65; }`, include `'Noto Sans Devanagari'` (`font-size-adjust: from-font`), lift `.text-[9px]`/`.text-[10px]` to `0.75rem` (`12px`) and inputs/cells to `14px`, and format Marathi numbers/dates with `mr-IN-u-nu-latn`.

4. **Prefilled `"University Board"` Dummy Defaults Polluting Submissions (`938cf02` — `CandidateAdmissionFormPage.tsx`, `routers/admissions.py`)**
   - **Symptom / What Broke:** Finalized applications and Scrutiny Excel exports stored literal `"University Board"` because applicants mistook prefilled bold default text for a placeholder and passed non-empty validation.
   - **Root Cause:** Draft save defaulted blank `board_university` to `"University Board"`, re-hydrating it as an actual input value.
   - **Exact Fix / Prevention Rule:** Store `None` (or `"NOT_APPEARED"` when applicable) instead of placeholder strings in `save_application`, strip legacy `"University Board"` / `"University / Board"` values to `""` on read/save/export, and use clean HTML `placeholder`s (`placeholder:text-slate-400 placeholder:font-normal`).

5. **Blank Dynamic Form Wizard Steps & Stale Builder Cache (`490ac88`, `0a5f480`, `6d5fecc` — `routers/form_builder.py`, `CandidateAdmissionFormPage.tsx`)**
   - **Symptom / What Broke:** Legacy/seeded `AdmissionFormConfig` shells opened empty wizard steps; choice fields saved with zero options; Form Studio edits didn't reflect immediately in applicant views.
   - **Root Cause:** Partial form configs lacked seeded child `AdmissionFormSection` / `CustomFormField` / `CategoryMasterConfig` / `DocumentMasterConfig` rows, and mutations missed global React Query invalidation and last-route guards.
   - **Exact Fix / Prevention Rule:** Call idempotent `ensure_config_defaults(db, cfg_uuid)` + frontend default section fallbacks (`490ac88`), enforce deduplicated non-empty `options_json` on `DROPDOWN`/`RADIO`/`CHECKBOX` (`6d5fecc`), block disabling the last active `AdmissionRouteConfig`, and invalidate form query keys globally (`0a5f480`).

6. **Flex Scroll Trap Clipping Split-Studio & Drawer Footers (`App.tsx`, `mwg-fb-split`, `mwg-table-wrapper`)**
   - **Symptom / What Broke:** Long workbenches, side-rails, or modal bodies overflowed off-screen without scrolling, hiding primary action buttons.
   - **Root Cause:** Flex items default to `min-height: auto` / `min-width: auto`, refusing to shrink inside `h-screen` / `100dvh` shells.
   - **Exact Fix / Prevention Rule:** Always pair `flex-1 min-h-0 overflow-y-auto` on scrollable flex bodies and `min-w-0` on horizontal wrappers containing `@container` `mwg-table-wrapper` tables.

---

## 4. Financial Ledger, Late Fees & Stage-Gating Edge Cases

1. **Mutating `fees_transactions` vs Immutable Trigger & System Maker-Checker (`migrations.py`, `fee_controls_service.py`, `fellowship_service.py`)**
   - **Symptom / What Broke:** Attempting `UPDATE`/`DELETE` on ledger rows or setting `approved_by_user_id = requested_by_user_id` on automated waivers raised PostgreSQL trigger/check exceptions.
   - **Root Cause:** `trg_fees_transactions_immutable` (`prevent_fees_ledger_mutation`) blocks all `UPDATE`/`DELETE` on `fees_transactions` and `fees_logs`, and `ck_fee_adjustments_maker_checker` forbids self-approval.
   - **Exact Fix / Prevention Rule:** Post append-only offsetting `REVERSAL` (`reversal_of_id`), `WAIVER`, `DISCOUNT`, or `REFUND` rows through `fee_posting_service.py` / `fee_controls_service.py` (voiding receipts as `"VOID"`), and set `approved_by_user_id = None` on automated system fellowship waivers (`fellowship_service.py`).

2. **Concurrent Receipt & RRC Outward Number Collisions (`776c65b` — `fee_posting_service.py`, `rrc_service.py`)**
   - **Symptom / What Broke:** Simultaneous webhook + return-URL payment verifications or parallel RRC title approvals hit `UniqueViolationError` on `receipt_number` or confirmation outward numbers.
   - **Root Cause:** Unserialized `MAX() + 1` / `COUNT() + 1` reads generate duplicate numbers under concurrent async requests.
   - **Exact Fix / Prevention Rule:** Issue `RCP/{INST}/{SESSION}/{seq:06d}` via atomic `INSERT ... ON CONFLICT (series_key, institute_id) DO UPDATE SET last_value = receipt_counters.last_value + 1 RETURNING last_value` (locking `StudentFeeItem` `FOR UPDATE` + unique `source_event_key`), and generate RRC outward numbers via `get_next_confirmation_letter_number()` across both `GeneratedLetter` and `RrcTitleSubmission`.

3. **Partial Payments Prematurely Marking `"PAID"` & Missing RAC Late Fines (`42a55c8`, `01c6f5d` — `fee_posting_service.py`, `late_fee_engine.py`)**
   - **Symptom / What Broke:** Custom partial payments marked the full `StudentFeeDue` as `"PAID"` and unlocked `COURSEWORK_ENROLL` early; historical overdue 6-month RAC submissions lacked `₹10/day` fines on the Fee Desk / Waivers screen.
   - **Root Cause:** `post_successful_payment` hardcoded `d.status = "PAID"` and `d.paid_amount = d.total_due_amount` instead of allocating `take_due = min(remaining, due_unpaid)`; past RAC report delays weren't synced into `StudentFeeDue`.
   - **Exact Fix / Prevention Rule:** Accumulate `d.paid_amount += take_due` and set `d.status = "PAID"` **only** when `d.outstanding_amount <= Decimal("0.00")` else `"PARTIAL"` (`42a55c8`), fall back to `FeeHead.stage_gate_code` when `due.fee_head_id` is null, and run idempotent `sync_scholar_academic_late_fines()` (`01c6f5d`) on Fee Desk / Waivers load.

4. **`Student` vs `PhDStudent` ID Split & `"DUE"`/`"OVERDUE"` Bypass in Stage-Gating (`1d7793e` — `services/stage_gating_service.py`)**
   - **Symptom / What Broke:** Scholars with unpaid `"DUE"` or `"OVERDUE"` milestone dues bypassed Coursework, RRC, or Thesis fee gates, or `evaluate_stage_barrier()` missed `FeeAccount` when passed `PhDStudent.id`.
   - **Root Cause:** `evaluate_stage_barrier()` queried only `status.in_(("PENDING", "PARTIAL"))`, missed `due.stage_gate_code == gate_code` when `blocks_stage_gate` was null, and didn't cross-resolve `PhDStudent.id` ↔ `Candidate.id` ↔ `Student.id`.
   - **Exact Fix / Prevention Rule:** Cross-resolve `PhDStudent` ↔ `Student` ↔ `Candidate` first in `evaluate_stage_barrier()`, check `status.in_(("PENDING", "PARTIAL", "DUE", "OVERDUE"))` across `is_prereq or is_current_gate or is_overdue`, enforce via `assert_stage_barrier_cleared()`, and bind `blocks_stage_gate` **only to Installment #1** on split plans.

---

## 5. PDF Shaping, Biometrics, Chat & Mobile (`dynamic_shell`) Gotchas

1. **Broken Marathi Conjuncts & Unescaped XML Crashes in ReportLab (`pdf_fonts.py`, `letter_pdf_generator.py`)**
   - **Symptom / What Broke:** Marathi PDFs rendered detached *halants*, misplaced `ि` (*velanti*), or `▪` boxes, and `Paragraph()` crashed on `&` or `<` in thesis titles.
   - **Root Cause:** ReportLab `TTFont` skips OpenType Indic ligature/reordering tables unless HarfBuzz shaping is enabled, and `Paragraph` parses strings as XML.
   - **Exact Fix / Prevention Rule:** Install `uharfbuzz`, register `TTFont("NotoSansDevanagari", path, shapable=True)` (`pdf_fonts.py`), and pass every dynamic field through `clean_pdf()` XML entity escaping.

2. **Beard Mask False-Positives, Blue-Pen Rejections & WASM Init Races (`FaceVerificationPhotoUpload.tsx`, `SignatureVerificationUpload.tsx`)**
   - **Symptom / What Broke:** Bearded candidates failed photo verification as `"Wearing a face mask"`, blue ballpoint signatures failed color-noise checks, and parallel WASM loads glitched WebGL contexts.
   - **Root Cause:** Lower-lip landmarks `L[13,14]` darkened on beards, saturation checks treated blue ink as colored backgrounds, and `Promise.all` raced MediaPipe WASM initialization.
   - **Exact Fix / Prevention Rule:** Initialize the 5 MediaPipe models **sequentially**, sample `noseTip L[1]` for mask detection, and exempt blue ballpoint ink (`b > r + 20 && b > g + 10 && luma < 175`) in `SignatureVerificationUpload.tsx`.

3. **Supervision Chat `404`/`403` for Pre-PRN Scholars & Polling Overhead (`e888028` — `supervision_chat_service.py`, `routers/supervision_chat.py`)**
   - **Symptom / What Broke:** Guides opening chat for newly allotted pre-PRN scholars (passing `Student.id` or `Candidate.id`) hit `404`/`403`, and high-frequency polling repeatedly scanned message rows.
   - **Root Cause:** Threads reference `phd_students.id` while Guide Allocations emit `students.id`, pre-PRN scholars lacked `PhDStudent` rows or synced `guide_id`/`co_guide_id`, and unguarded polls queried messages even when unchanged.
   - **Exact Fix / Prevention Rule:** Resolve `PhDStudent.id | Candidate.id | Student.id` via `_resolve_phd_student_by_any_id()`, lazily create `PRN-PROV-*` rows in `_auto_provision_phd_student_if_allotted()`, sync `guide_id`/`co_guide_id` from active `GuideAllocation` (`commit()` when `db.new`/`db.dirty`), and short-circuit delta polling in `O(1)` when `after_seq >= thread.message_count`.

4. **Flutter Production Password Leak, Missing `INTERNET` Permission & Port Fallbacks (`f10acac`, `03ed04b`, `2e09a9c` — `api_client.dart`, `AndroidManifest.xml`, `build.gradle.kts`, `app_config.dart`)**
   - **Symptom / What Broke:** Verbose Dio interceptors risked logging `auth/login` passwords; release Android APKs threw `SocketException` on every API call; local Flutter Web missed port `8004`.
   - **Root Cause:** Raw `options.data` was printed to `debugPrint`; `main/AndroidManifest.xml` lacked `INTERNET` (only auto-injected in debug); `AppConfig._determineApiUrl` lacked `--dart-define` priority and port `8004`.
   - **Exact Fix / Prevention Rule:** Use `_SecurityLoggingInterceptor` (`api_client.dart`) to disable body logging in `prod` and redact `password -> '[REDACTED]'` in `beta`, add `<uses-permission android:name="android.permission.INTERNET"/>` in `main/AndroidManifest.xml` + `beta`/`prod` Gradle `productFlavors` (`03ed04b`), and check `String.fromEnvironment('API_BASE_URL')` first in `AppConfig._determineApiUrl` (`2e09a9c`).

5. **Cold-Boot Logout on Flaky Networks & Stale Mobile Tabs (`21beac5`, `5419276` — `auth_provider.dart`, `dynamic_shell_screen.dart`)**
   - **Symptom / What Broke:** Scholars opening the app on weak campus Wi-Fi were logged out when boot `GET /api/auth/me` timed out, or saw closed modules from hardcoded fallback tab lists.
   - **Root Cause:** `checkInitialAuth()` wiped `FlutterSecureStorage` on any network error instead of only `401`, and `DynamicShellScreen` fell back to static client lists.
   - **Exact Fix / Prevention Rule:** Clear stored credentials in `AuthNotifier.checkInitialAuth()` **strictly on `statusCode == 401`**—preserving `AuthStatus.authenticated` from cached storage with `offlineNotice` on network/5xx failures (`21beac5`)—and refresh server-driven `MobileScreenConfig` on `AppLifecycleState.resumed` (`home` locked via `is_locked=True`, `5419276`).

6. **Seed & E2E Fixture FK / Required-Column Drift (`1d2158b`, `2868bf8` — `core/seed_demo_thesis.py`, `scripts/e2e_seed_charged_candidate.py`)**
   - **Symptom / What Broke:** Demo and Playwright money-path seed scripts failed mid-run with foreign-key violations on `cycle_id` or `NotNullViolation` / age-check errors on `candidates.dob`.
   - **Root Cause:** Seeders hardcoded stale UUIDs instead of resolving an active `AdmissionCycle` belonging to the target `Institute`, or omitted newly added compulsory schema columns (`dob`, `form_config_id`).
   - **Exact Fix / Prevention Rule:** Dynamically query or upsert `(Institute, AdmissionCycle, AdmissionFormConfig)` inside seeders (`1d2158b`), populate compulsory fields (`dob >= 18 yrs`, `2868bf8`), and run all seeders inside CI smoke suites so schema drift fails fast.

---

## 6. Rapid Pre-Ship Bug-Audit Checklist (10-Point Gate)

| # | Layer | Mandatory Pre-Merge Check |
| :--- | :--- | :--- |
| **1** | **Postgres RLS** | Every new tenant table has **both** `ENABLE` and `FORCE ROW LEVEL SECURITY` + `set_config(..., true)`. |
| **2** | **Tenant Provisioning** | Multi-row onboarding uses `await db.flush()` + single final `commit()` + `IntegrityError` rollback; uniqueness checks include `is_deleted == True` rows when DB indexes are absolute. |
| **3** | **Anti-IDOR Scope** | Child endpoints (`/sections/{id}`, `/fields/{id}`, `/dues/{id}`) verify parent `institute_id` via `ensure_in_scope` (`404`, never `403`). |
| **4** | **Super Admin UX** | Dashboards render skeletons/selector prompts when `isSuperAdmin && !selectedInstituteId` (zero fake `0` flashes); entity detail routes pass `entity.institute_id` downstream. |
| **5** | **Auth & RBAC** | Multi-identifier login loops `.scalars().all()`; phone inputs strip `+91`/`0` **before** `.slice(0, 10)` without HTML `maxLength={10}`; `HIGH_RISK_MODULES` never inherit umbrella permissions. |
| **6** | **Startup & ORM** | Every model is imported in `models/__init__.py`; additive migrations run before `seed_data()` and `sync_permission_registry()`. |
| **7** | **React 19 & Marathi** | `WholeSiteTranslator` mutates `Text.data` in-place (zero `<span>` wrappers); `:lang(mr)` sets `line-height: 1.65`; forms style `:user-invalid` (never `:invalid`) and never save placeholder text as DB defaults. |
| **8** | **Layout & Scroll** | Fixed-shell flex panes use `flex-1 min-h-0 overflow-y-auto` + `min-w-0` around `@container` `mwg-table-wrapper` tables. |
| **9** | **Money & Gates** | `fees_transactions` is append-only (`REVERSAL`/`WAIVER` only); partial payments set `"PAID"` only at `outstanding <= 0`; `stage_gating_service` checks `("PENDING","PARTIAL","DUE","OVERDUE")` across `PhDStudent` ↔ `Student` ↔ `Candidate`. |
| **10** | **PDF & Mobile** | ReportLab uses `uharfbuzz` (`shapable=True`) + `clean_pdf()`; Flutter redacts login bodies (`_SecurityLoggingInterceptor`), declares `INTERNET` in `main/AndroidManifest.xml`, and logs out on boot **only** on `401`. |

