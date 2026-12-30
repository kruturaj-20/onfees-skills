# Reference 01 — Multi-Tenancy, `FORCE RLS`, 5-Way Auth, Granular RBAC, Policy Settings, HR/Committees & Audit

> **Starter Code & Full Table Catalog:** Copy starter files from [Template Pack A — Backend Core](./../templates/backend-core-pack.md) and see [Reference 09 — Complete 168-Table Schema & `deps.py` Catalog](./09-complete-168-table-schema-and-deps-catalog.md).

---

## 1. Universal Base Model (`AuditMixin`), Primary Tenant Shield & Safe UUIDs

- 150 operational tables inherit `AuditMixin` (`created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`, `is_deleted`), while 18 append-only/session tables intentionally omit it (see [Ref 09](./09-complete-168-table-schema-and-deps-catalog.md)). Always filter `Model.is_deleted == False`.
- **Primary System Tenant Shield (`institutes.py`):** `Institute.code == "ONFEES_PHD"` (`^[A-Z0-9_-]{2,20}$`) is hard-blocked (`400`) from deactivation (`is_active=False`) or deletion. Soft-deleting any tenant cascades `AdmissionFormConfig(is_deleted=True, is_registration_open=False)` and `User(is_active=False)`.
- **Anti-Enumeration Tenant Check (`deps.py`):** `ensure_in_scope(scope, entity.institute_id)` raises **`404 Not Found` (never `403`)** when a tenant user probes another organization's UUID.

---

## 2. Defense-in-Depth Multi-Tenancy (`institute_id` + `FORCE ROW LEVEL SECURITY`)

1. **Application Scope (`resolve_institute_scope` / `require_institute_scope`):** Tenant actors are locked strictly to their DB `institute_id`. `SUPER_ADMIN` passes `?institute_id=<uuid>`; unscoped calls to tenant hubs return `[]` or `400` (zero cross-tenant merge).
2. **PostgreSQL Kernel Isolation (`rls.py` + `migrations_rls.py`):**
   - Binds transaction-local GUCs (`set_config(..., true)`): `app.rls_enabled`, `app.bypass_rls`, `app.current_institute_id`.
   - Always run **both** `ENABLE ROW LEVEL SECURITY` and **`FORCE ROW LEVEL SECURITY`** (so the app's table-owner DB role cannot bypass RLS).
   - Shared RBAC tables (`user_types`, `user_type_permissions`) allow `OR institute_id IS NULL` in `USING` while locking `WITH CHECK` writes strictly to the caller's `institute_id`.

---

## 3. Multi-Portal Auth, 5-Way Candidate Login, Dual-Role Convergence & 3 Recovery Flows (`routers/auth.py`)

1. **Portal Separation &Suspended-Tenant Lock:** `portal: Literal["admin", "student"]` blocks cross-portal logins (`403`). Suspended tenants (`not inst.is_active or inst.is_deleted`) block all logins except `SUPER_ADMIN`.
2. **Identifier Matching & Multi-Row Password Loop:**
   - Staff/Guides match `username | email | 10-digit regex-stripped phone`.
   - Candidates match **5 identifiers**: `email | candidate_reg_no | AdmissionApplication.application_no | phone | last-10 digits`.
   - **Critical Pattern:** Iterate `.scalars().all()` (never `.first()`) verifying `verify_password` across all matched rows so historical duplicate phone numbers never lock out active accounts!
   - `?token=` query-param fallback on `get_current_token_payload` supports `<iframe src>` / `window.open` PDF previews and SSE streams.
3. **Bidirectional Staff ↔ Guide Convergence & Cross-Table Auto-Sync:**
   - `get_current_user` auto-provisions a linked shadow `User(user_type="GUIDE")` for `"guide"` tokens; conversely, `GET /api/auth/me` merges the 4 `GUIDE_*` modules when a Staff user (`HOD`, `DEAN`) has an active `Guide` row, and password updates sync across `User.hashed_password` ↔ `Guide.password_hash`.
   - `_sync_guide_or_referee_profile_if_applicable` (`users.py`) automatically upserts `Guide` (`8/6/4` cap, `FAC-{HEX6}`) or `UniversityRefereeMaster` whenever a `User` is created/imported with role `GUIDE` or `REFEREE`.
4. **3 Self-Service Account Recovery Paths + `CANDIDATE_LOGINS` Desk:**
   - **Path 1 (Zero-OTP DOB + Mobile):** `POST /api/auth/reset-password` verifying identifier + exact `dob` (`>=18` yrs on candidate reg, `>=21` on guide) + last-10 mobile digits.
   - **Path 2 (Mobile OTP):** `MobileOtpChallenge` (`bcrypt`-hashed 6-digit OTP, `300s` TTL, burned after `5` failed attempts), plus admin mobile-first provisioning (`MOB-{YEAR}-{last6}`).
   - **Path 3 (Secondary Email Recovery):** `EmailRecoveryChallenge` (`600s` TTL, masked hint `ab***z@domain.com`) that **reveals a forgotten Primary Login Email** AND resets the password.
   - **Auth Preference Endpoints:** `PATCH /api/auth/sidebar-preferences` (`SUPER_ADMIN` & `INSTITUTE_ADMIN` only; caps `pinned_views <= 25`, `section_order <= 20`, `item_parent <= 80`) and `PATCH /api/auth/language` (`"en" | "mr"`).

---

## 4. 5-Layer RBAC, Lockout Guards, Maker-Checker Delegation & High-Risk Non-Inheritance

1. **Code-First Registry (`permission_registry.py`):** Startup runs `sync_permission_registry(session)` + `validate_api_registry_coverage(app) == []` across all routers. Saving role permissions clamps `can_add/edit/delete/approve/import/export/assign = flag and can_view`.
2. **4 Non-Negotiable Lockout Guards (`users.py`, `rbac.py`):**
   - (a) Cannot deactivate/delete own account; (b) Cannot deactivate/delete/demote the last active `SUPER_ADMIN`; (c) Cannot strip `RBAC:view` or `RBAC:edit` from `SUPER_ADMIN` or caller's own `user_type_id`; (d) Cannot delete custom `UserType` while `active_users > 0`.
3. **11 `HIGH_RISK_MODULES` Non-Inheritance Rule (`deps.py` & `AuthContext.tsx`):**
   - `EXAMINER_CONFIDENTIAL`, `INSTITUTE`, `RBAC`, `SCRUTINY_UNIVERSITY_COPY`, `GUIDE_QUOTA_OVERRIDE`, `SUPERVISION_CHAT_AUDIT`, `REFEREE_MASTER_PANEL`, `FINAL_VIVA_FILE`, `FINANCE_COA_GL`, `FINANCE_PERIOD_CLOSE`, and `BANK_ACCOUNTS` **never** inherit permissions from parent umbrella modules!
4. **Maker-Checker RBAC Delegation Queue (`RbacPermissionAuditHistory`):**
   - Non-Super-Admin changes to `is_delegated_admin`, `delegated_modules` (`USER_MANUALS` always preserved), or `INSTITUTE_ADMIN` accounts queue as `PENDING_APPROVAL` in `rbac_permission_history`; `/api/rbac/history/{id}/decide` blocks self-approval (`403`).
   - `SUPER_ADMIN`-only `bank_maker_checker_role` (`MAKER` vs `CHECKER`) auto-syncs `UserPermissionOverride` on `BANK_ACCOUNTS`.
5. **Transitive Organizational Data Scope (`resolve_user_data_scope`):** Expands `department_id` + `allowed_department_ids` into `department_names`, parent `faculty_ids`, and child `stream_ids`.
6. **Access Control Workbench (`AccessControlPage.tsx`):** 7 statutory role presets, Role Cloning, Live Sidebar Menu Preview (`PreviewMenuResponse`), and Multi-Source Account Directory (`STAFF_USER | GUIDE_MASTER | REFEREE_MASTER`).

---

## 5. 3-Tier Tenant Policy Cascade (`phd_settings_service.py`), HR, Committees & Forensic Audit

- **`PhdFlowConfig` (`models/synopsis.py` — `config_key`, `config_value` JSONB):** Resolves `DEFAULT_PHD_SETTINGS` (11 canonical policy keys incl. `GUIDE_CAPACITY_RULES`, `SUPERVISION_180_DAY_RULES`, `THESIS_WORKFLOW_GATES`, `REFEREE_PANEL_RULES`, `HUB_ATTENTION_DESKS`) → Global DB (`institute_id IS NULL`) → Tenant Override (`institute_id == X`) with `before -> after` audit logs. `UiTranslationOverride` hides `is_official_legal_text=True` drafts from `/translations/public` until `approved_by_university == True`.
- **Employees Multi-Sheet `.xlsx` (`employees.py`):** Excludes `SUPER_ADMIN` & `GUIDE`, generates `EMP-0001` codes, and exports a multi-sheet workbook (`Role Summary` + `All Employees` + 1 sheet per Role).
- **Committees (`committees.py`):** `{TYPE}-{SLUG10}-{HEX4}` codes, bulk member CSV/XLSX import (`create_portal_accounts=True` auto-creating custom roles + accounts), and `REFEREE` committee auto-sync to `RacCommittee.referee_committee_id`.
- **Forensic Audit Logs (`audit_logs.py`):** Restricted strictly to `SUPER_ADMIN` & `INSTITUTE_ADMIN`; `_enrich_audit_log_items` resolves actor names/roles **non-destructively at read time** without mutating `system_audit_logs`.
