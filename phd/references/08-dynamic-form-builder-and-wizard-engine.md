# Reference 08 — Complete No-Code Dynamic Form Builder & Multi-Step Applicant Wizard Engine

> **Drop-In Models, Deep-Clone & Renderer Code:** Copy ready-to-run SQLAlchemy models, deep-clone logic, 3-mode fee gate, and React field renderer / `CustomResponseDisplay.tsx` from [Template Pack F — Dynamic Form Builder Pack](./../templates/dynamic-form-builder-pack.md).

This blueprint documents the complete **No-Code Form Studio (`AdminFormBuilderPage.tsx` + `routers/form_builder.py`)** and **Multi-Step Form Filling & Locking Wizard (`CandidateAdmissionFormPage.tsx` + `form_fee_service.py`)** so you can build configurable admission forms, job applications, vendor KYB onboarding, patient intake, grant proposals, or licensing forms without ever running schema migrations when fields change.

---

## 1. The 7-Table Relational + JSONB Form Architecture (`models/form_builder.py`)

Every form belongs to a tenant (`institute_id`) and optionally binds to an operational cycle (`AdmissionCycle.form_config_id`):

| # | Table / Model | What Admins Configure Without Code |
| :--- | :--- | :--- |
| **1** | **`AdmissionFormConfig`** | Master form shell: `phd_batch_year`, `form_title`, public CTA `button_label`, `badge_tag`, `registration_start_date` / `registration_end_date`, `is_registration_open`, `declaration_text`, `show_candidate_photo`, `show_candidate_signature`, `validate_phone_strict`, `validate_email_strict`, `pdf_template_theme` (`MODERN \| CLASSIC \| MINIMAL \| HERITAGE`), `display_order`, plus Application Fee & Bank Routing settings. |
| **2** | **`AdmissionRouteConfig`** | Form-scoped entry pathways (e.g., Route A Entrance, Route B Exemption, Direct, International, Custom Route C/D): `route_code`, `route_title`, `badge_label`, `description`, `pathway_behavior` (`PET \| EXEMPTION \| DIRECT`), `open_fee_amount` vs `reserved_fee_amount`, custom `fee_display_text`, `accent_theme` (`indigo \| purple \| emerald \| amber \| cyan`), `is_enabled`, `display_order`. |
| **3** | **`AdmissionFormSection`** | Ordered wizard step tabs (`PERSONAL`, `CONTACT`, `EDUCATION`, `EMPLOYMENT`, `FELLOWSHIP`, `RESEARCH`, `DOCUMENTS`, plus custom admin-added sections): `section_code`, `section_title` (renameable), `is_enabled`, `display_order`. |
| **4** | **`CustomFormField`** | Dynamic fields inside any section: `field_code`, `field_label`, `field_type` (`TEXT`, `NUMBER`, `DROPDOWN`, `RADIO`, `CHECKBOX`, `DATE`, `FILE_UPLOAD`, `EMAIL`), `options_json` (for select/radio/checkbox), `is_required`, `is_enabled`, `display_order`, `placeholder`, `helper_text`, `min_length`, `max_length`, `min_value`, `max_value`, `regex_pattern`. |
| **5** | **`EducationCourseConfig`** | Dynamic **Qualification Grading Matrix** (`10TH`, `12TH`, `DIPLOMA`, `UG`, `PG`, `MPHIL`, `OTHER`): per-row toggles for `show_obtained_marks`, `show_out_of_marks`, `show_cgpa`, `show_sgpa`, `show_percentage`, `show_class_division`, `show_rank`, `is_required`, `is_enabled`, `display_order`. |
| **6** | **`CategoryMasterConfig`** | Per-form applicant/social categories (`GEN`, `OBC_NCL`, `SC`, `ST`, `EWS`, `PWD`): `is_fee_exempted` (auto-posts 100% fee waiver!) and `is_required_doc` (dynamically requires reservation proof upload). |
| **7** | **`DocumentMasterConfig`** | Per-form document checklist slots: `doc_code`, `doc_name`, `is_required`, `max_size_mb`, `allowed_formats` (`PDF,JPG,PNG`), `is_enabled`, `display_order`. |

### Hybrid Response Storage (`AdmissionApplication`)
- High-cardinality relational keys (`institute_id`, `candidate_id`, `cycle_id`, `form_config_id`, `stream_id`, `status`, `is_locked`, `fee_due_id`, `undertaking_version_no`) stay indexed SQL columns.
- Education rows save to `ApplicantEducationRecord`, uploaded files save to `ApplicantDocument`, and all dynamic `CustomFormField` answers save to `AdmissionApplication.custom_responses_json` (`JSONB`).

---

## 2. Admin Form Studio Capabilities (`AdminFormBuilderPage.tsx` & `routers/form_builder.py`)

1. **Split-Studio Workbench UI (`mwg-fb-split`):**
   - Collapsible Left Form Rail (`18rem` ↔ `3.5rem`) listing all forms with reorder arrows, active/closed status pills, and **Clone Form** buttons.
   - Top bar with tethered Schedule `[popover]` (`is-schedule`), Tools `[popover]` (`is-tools`), Copy Public Portal Link (`mwg-fb-copy-btn`), and **Specimen PDF Preview**.
   - Single-row scroll-snap studio tabs (`mwg-fb-tablist`):
     1. *Form Shell & Entry Routes* (`AdmissionRouteConfig` cards + theme pickers)
     2. *Wizard Sections & Custom Fields* (add/rename/reorder/toggle sections; add/edit/reorder custom fields with live type & regex config)
     3. *Education Matrix (`mwg-fb-matrix`)* (checkbox matrix toggling Marks / Out Of / CGPA / SGPA / % / Division / Rank per course row)
     4. *Categories & Fee Exemptions* (`CategoryMasterConfig`)
     5. *Document Checklist (`mwg-fb-docs-table`)* (`DocumentMasterConfig` formats, MB limits, mandatory switches)
     6. *Application Fee & Bank Account Mapping* (Fee Head, Amount, Collection Point, Bank Account selector with `BankApprovalBadge` triggering Super Admin `BankAccountSelectionRequest`)
     7. *Statutory Undertaking & Anti-Ragging* (embeds `UndertakingTemplatesManager` for versioned `EN` / `मराठी` legal clauses)
2. **Single-Call Full Hydration (`GET /api/form-builder/configs/{id}/full`):**
   - Returns `FullConfigData` (all 7 config tables + `deadline_info` in IST + active streams + fee heads + approved bank accounts + active undertaking template) in one roundtrip.
3. **1-Click Deep Form Cloning (`POST /api/form-builder/configs/{id}/clone`):**
   - Transactionally clones the form shell, all sections (remapping old `section_id` → new `section_id` on every cloned `CustomFormField`!), education courses, categories, document checklist, routes, and optional fee settings into a closed draft (`cloneOpenImmediately = false` by default so admins review before opening).
4. **4-Theme Specimen PDF Generator (`GET /api/form-builder/configs/{id}/specimen-pdf?theme=...&lang=en|mr`):**
   - Renders a realistic populated sample PDF using `ReportLab` + `uharfbuzz` in **`MODERN`**, **`CLASSIC`**, **`MINIMAL`**, or **`HERITAGE`** theme and in English or Marathi so admins verify print layout before launch.
5. **Mid-Cycle Applicant Notify & Unlock (`POST /api/form-builder/configs/{id}/notify-applicants`):**
   - When an admin adds a new required field or document to a live form, one action creates active `CandidateEditPermission` rows (`candidate_edit_permissions`, with field-level edits audited in `CandidateEditAuditLog`) and dispatches notifications so submitted applicants complete the new requirement.
   - **Safety Guards:** Blocks disabling or deleting the last enabled `AdmissionRouteConfig` (`400`), syncs `EducationCourseConfig` toggles bidirectionally with `education_*` `CustomFormField`s, increments `fee_settings_version + 1` when fees change after `applicant_count > 0`, and note that `models/form_builder.py` houses **12 tables total** (the 7 Form Studio tables above plus `FacultyMaster`, `DepartmentMaster`, `StreamMaster`, `ExemptionCategoryMaster`, and `GuideInstituteAffiliation`).

---

## 3. 3-Mode Application Fee Gate & Immutable Snapshot (`form_fee_service.py`)

Forms support **three configurable fee collection points** (`AdmissionFormConfig.fee_collection_point`):

| Mode | `fee_collection_point` | Runtime UX & Gate Behaviour |
| :--- | :--- | :--- |
| **Mode A (Pay to Start)** | `BEFORE_FILL` | Creates `StudentFeeDue` (`ADM_APP`) immediately on registration/start; locks wizard tabs behind the payment card until `StudentFeeDue` is `PAID` (or 100% category-exempted). |
| **Mode B (Pay to Submit)** | `BEFORE_SUBMIT` | Allows filling and draft-saving all sections freely; requires `StudentFeeDue` (`ADM_APP`) payment before **Final Submit & Lock** succeeds. |
| **Mode C (Submit Then Pay)** | `BEFORE_SCRUTINY` *(or `is_legacy_fee_flow`)* | Allows Final Submit first (which snapshots `student_fee_items` / `CHARGE` + category `WAIVER` on ledger); blocks Scrutiny / Hall Ticket until paid. |

- **Immutable Fee Snapshot:** On application creation/submit, `AdmissionApplication.fee_settings_snapshot_json` stamps `fee_settings_version`, `fee_amount`, `fee_collection_point`, and effective `bank_account_id` so changing form fees later never alters in-flight applicants.

---

## 4. Applicant Multi-Step Wizard & Smart Conditional Validation (`CandidateAdmissionFormPage.tsx`)

1. **Live IST Window Guard:** 30-second client timer (`nowTickMs`) + backend `evaluate_form_deadline_status` enforce exact `Asia/Kolkata` start/end timestamps (`is_before_start`, `is_closing_today`, `is_deadline_expired`), blocking late edits cleanly.
2. **Non-Blocking Draft Saves + Cross-Tab Final Validation:**
   - Applicants jump freely across enabled `AdmissionFormSection` tabs saving partial drafts (`is_final_submission = false`).
   - Clicking **Final Submit** runs deterministic validation across all enabled sections, `CustomFormField` rules (`is_required`, `min/max_length`, `min/max_value`, `regex_pattern`), enabled `EducationCourseConfig` columns, conditional documents, MediaPipe biometric photo/signature, Anti-Ragging ref, and Undertaking acceptance.
   - If anything is missing, opens an **Incomplete Sections Summary Modal** (`incompleteSectionsList`) listing exact missing items per tab; clicking any item switches `activeStepCode` to that tab and focuses the field!
3. **Smart Conditional Document & Route Rules:**
   - Exemption proof slots (`isExemptionOrQualifyingDoc`) automatically hide for Entrance-only (`PET`) applicants and become required for `EXEMPTION` applicants.
   - Caste/Category proof slots (`isCasteDocument`) automatically relax for `OPEN / GENERAL` applicants and become mandatory when `isReservedCasteCategory(category)` is true.
4. **Post-Submit Locked View & Student Scrutiny Copy PDF:**
   - Once submitted (`is_locked = true`), inputs become read-only (unless unlocked by Scrutiny Staff via `StaffEditUnlockPage`), displaying a green confirmation banner and a **Download Student Copy PDF** button (`/api/admissions/{id}/scrutiny-copy/student`).
5. **Universal Dynamic Answer Renderer (`CustomResponseDisplay.tsx`):**
   - Renders any `custom_responses_json` value across Scrutiny Desks, Profile Drawers, and Print views: detects `data:` URLs and `/api/` or `https://` file links to render styled download/view pills (`[Attached File: name]` in print mode), formats booleans as `Yes`/`No`, joins arrays, and pretty-prints nested JSON.
