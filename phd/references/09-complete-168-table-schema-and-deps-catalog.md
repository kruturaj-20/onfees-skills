# Reference 09 — Complete 168-Table Schema Inventory, Dual-Student Architecture & `deps.py` Security Guards

This reference provides the exact table-level inventory across all **36 files in `backend/app/models/`** (`base.py`, `__init__.py`, and **34 model modules declaring 168 PostgreSQL tables**) plus every authentication/RBAC dependency in `backend/app/core/deps.py`.

---

## 1. Critical Cross-Schema Architectural Rules & Gotchas

1. **Dual Enrolled-Entity Architecture (`Student` vs `PhDStudent`):**
   - **`Student` (`students` in `models/student.py`):** Anchors **Fees, Payments, Guide Allocations (`guide_allocations`), and Mutual-Consent Guide Requests (`guide_requests`)**. Created automatically when blocking admission fees reach `₹0` (or pre-provisioned as `MERIT-{app_no}` during Merit Allocation).
   - **`PhDStudent` (`phd_students` in `models/admission.py`):** Anchors **all post-admission academic lifecycle modules** (Coursework, RRC, Shodhgangotri, 6-Month RAC, Publications, Synopsis, Pre-Viva, Draft/Final Thesis, Referees, Final Viva, Supervision Chat, and 180-Day Working Logs) and stores statutory clock anchors (`title_approved_at`, `rac_eligibility_due_at`, `synopsis_permission_granted_at`, `pre_viva_cleared_at`, `thesis_eligible_after`).
   - **Self-Healing Bridge:** `get_current_candidate` (`deps.py`) and `supervision_chat_service.py` lazily backfill a missing `PhDStudent` from `Student` + active `GuideAllocation` (`supervisor` / `co_supervisor`) strictly within `st.institute_id`.
2. **`AuditMixin` vs Append-Only `[NO AuditMixin]` Tables:**
   - 150 tables inherit `AuditMixin` (`created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`, `is_deleted`).
   - **18 tables intentionally omit `AuditMixin`** (either immutable append-only ledgers/audit trails or lightweight session/slot tables): `system_audit_logs`, `fees_transactions`, `fees_logs`, `rate_limit_buckets`, `receipt_counters`, `gateway_webhook_events`, `chatbot_logs`, `guide_seat_transaction_logs`, `university_committee_audit_logs`, `pet_exam_centers`, `cbt_questions`, `cbt_exam_sessions`, `rac_interview_schedules`, `candidate_interview_slots`, `rac_interview_evaluations`, `rac_interview_score_audit_logs`, `composite_merit_rankings`, `merit_lists` *(has manual `is_deleted`)*, `merit_list_entries`.
3. **Database-Level Immutability & Maker-Checker Constraints:**
   - **Triggers:** `trg_fees_transactions_immutable` & `trg_fees_logs_immutable` (`prevent_fees_ledger_mutation` blocking `UPDATE`/`DELETE`); `trg_prevent_supervision_chat_delete` (`prevent_supervision_chat_delete` blocking hard `DELETE` and soft-delete `is_deleted = TRUE` on `supervision_chat_messages`).
   - **DB Check Constraints:** `ck_fee_adjustments_maker_checker` (`approved_by_user_id IS NULL OR requested_by_user_id IS DISTINCT FROM approved_by_user_id`) and `ck_payment_refunds_maker_checker`. *(System-posted fellowship waivers set `approved_by_user_id = None` to satisfy this check.)*
   - **Key Partial Unique Indexes:** `ux_fee_structures_one_active` (`NULLS NOT DISTINCT`), `ux_allocations_one_active_primary` (one active primary supervisor per student), `ux_institute_bank_accounts_one_default`, `ux_phd_flow_configs_tenant_key` / `_global_key`.
4. **`models/__init__.py` Registration Rule:**
   - Every table-defining class MUST be imported in `models/__init__.py` before `Base.metadata.create_all` runs in `seed_data()`; otherwise tables like `EmailRecoveryChallenge`, `CourseworkGrade`, `CourseworkSequenceReport`, `ScholarAttendanceRecord`, or `SubmissionEmailOtp` only exist after `migrations.py` runs!
5. **`RLS_TENANT_TABLES` vs Application-Layer Scoping:**
   - `migrations_rls.py` installs `FORCE ROW LEVEL SECURITY` on 50 core tables; child tables without a direct `institute_id` column (e.g., `cycle_department_seats`, `applicant_documents`, `merit_list_entries`) or newer tables not yet in `RLS_TENANT_TABLES` rely on parent joins + mandatory application-layer `institute_id` filtering (`resolve_institute_scope` + `ensure_in_scope`). `migrations_tenant_isolation.py` demonstrates the standard additive backfill pattern (`ADD COLUMN institute_id` → `UPDATE ... FROM admission_cycles` → `CREATE INDEX`).

---

## 2. Complete 36-File / 168-Table Domain Map

| Model File | Tables Declared (`__tablename__`) |
| :--- | :--- |
| `institute.py` (1) | `institutes` (`code` unique; `"ONFEES_PHD"` protected from deactivate/delete) |
| `user.py` (4) | `user_types` (`institute_id` NULL=global), `users` (scopes, `is_delegated_admin`, `bank_maker_checker_role`, `sidebar_preferences`), `mobile_otp_challenges`, `email_recovery_challenges` |
| `rbac.py` (4) | `modules`, `user_type_permissions` (`8` action flags), `user_permission_overrides`, `rbac_permission_history` (maker-checker admin delegation & role-change queue) |
| `audit_log.py` (1) | `system_audit_logs` (`[NO AuditMixin]`, read-time actor enrichment) |
| `alert.py` (2) | `system_notifications` (4 nullable recipient FKs), `communication_delivery_logs` (`EMAIL \| SMS` multi-channel audit) |
| `form_builder.py` (12) | `faculties_master`, `departments_master`, `streams_master`, `exemption_categories_master`, `guide_institute_affiliations`, `admission_form_configs`, `admission_form_sections`, `custom_form_fields`, `category_master_configs`, `education_course_configs`, `document_master_configs`, `admission_route_configs` |
| `admission_cycle.py` (3) | `admission_cycles`, `cycle_department_seats` (12 Maharashtra roster columns), `exemption_types_config` (9 qualifying exam rules) |
| `candidate.py` (1) | `candidates` (`candidate_reg_no`, `secondary_email`, `converted_student_id`, `is_international_candidate`) |
| `student.py` (1) | `students` (`enrollment_number`, fee/allocation-side student record) |
| `admission.py` (9) | `admission_applications` (scores, scrutiny, undertaking & fee snapshots), `applicant_education_records`, `applicant_documents` (versioning + OCR/AI fields), `application_status_logs`, `candidate_edit_permissions`, `candidate_edit_audit_logs`, `phd_students`, `undertaking_templates`, `application_scrutiny_snapshots` |
| `bulk_import.py` (1) | `import_batches` (`batch_code`, `file_sha256`, `ALL_OR_NOTHING \| VALID_ONLY`, `staged_rows_json`, `errors_json`) |
| `pet_exam.py` (3) | `pet_exam_centers`, `cbt_questions`, `cbt_exam_sessions` (`tab_switch_count`, `answers_json`) |
| `question_paper.py` (3) | `subject_question_papers` (rolling 20-version history), `exam_session_configs`, `question_bank_items` (`question_hash` SHA-256) |
| `rac_merit.py` (7) | `rac_interview_schedules`, `candidate_interview_slots`, `rac_interview_evaluations` (3×10 rubric + lock), `rac_interview_score_audit_logs`, `composite_merit_rankings`, `merit_lists`, `merit_list_entries` |
| `guide.py` (6) | `guides` (`8/6/4`, international & co-guide pools, address privacy), `guide_capacity_periods` (`1+1` semester revisions), `guide_quota_requests`, `guide_stream_mappings`, `guide_seat_matrices`, `guide_seat_assignments`, `guide_seat_transaction_logs` *(7 tables total in `guide.py`)* |
| `allocation.py` (1) | `guide_allocations` (`supervisor \| co_supervisor`, `REGULAR \| INTERNATIONAL \| CO_GUIDE`, `ux_allocations_one_active_primary`) |
| `guide_request.py` (3) | `guide_requests` (`PENDING -> GUIDE_ACCEPTED -> APPROVED \| TAKEN_BACK`), `guide_activity_logs`, `guide_certificates` |
| `guide_supervision.py` (5) | `scholar_stage_reviews`, `scholar_review_history`, `supervision_meetings`, `supervision_action_items`, `scholar_action_requests` |
| `committee.py` (4) | `university_committees`, `university_committee_members`, `university_committee_scholar_assignments`, `university_committee_audit_logs` |
| `coursework.py` (14) | `coursework_batches`, `coursework_elective_subjects`, `coursework_elective_sub_batches`, `coursework_teaching_assignments`, `coursework_enrollments`, `coursework_attendance`, `coursework_assessments`, `coursework_questions`, `coursework_exam_sessions`, `coursework_grades`, `coursework_sequence_reports`, `scholar_attendance_records`, `guide_coursework_schedules`, `coursework_seminar_schedules` |
| `rrc.py` (3) | `rrc_title_submissions`, `rrc_decisions`, `shodhgangotri_submissions` |
| `rac_committee.py` (3) | `rac_committees`, `rac_progress_reports` (`delayed_days`, `late_fine_amount`), `rac_period_documents` |
| `publication.py` (1) | `scholar_publications` (`GROUP_I \| GROUP_II_SCOPUS_WOS \| PEER_REVIEWED`, `PATENT`) |
| `synopsis.py` (6) | `synopsis_permissions`, `synopsis_submissions`, `pre_viva_schedules`, `pre_viva_attempts`, `phd_flow_configs` (`config_key`, `config_value`), `ui_translation_overrides` |
| `thesis.py` (5) | `final_thesis_submissions`, `submission_email_otps`, `plagiarism_verifications` (`LEVEL_0..3`), `thesis_draft_versions`, `thesis_final_versions` |
| `referee.py` (7) | `referee_panels`, `university_referee_masters`, `referee_nominees` (`magic_token` 90d), `referee_evaluation_reports`, `referee_access_logs`, `joint_evaluation_reports`, `guide_thesis_evaluation_reports` |
| `viva.py` (1) | `final_viva_schedules` (`DEGREE_AWARDED \| RE_VIVA_REQUIRED \| DEGREE_REJECTED`) |
| `supervision_chat.py` (7) | `supervision_chat_threads`, `supervision_chat_messages`, `supervision_chat_message_edits`, `supervision_chat_attachments`, `supervision_chat_read_receipts`, `scholar_working_day_logs`, `scholar_180_day_certificates` |
| `fees.py` (37) | `academic_sessions`, `institute_payment_accounts`, `institute_bank_accounts`, `bank_account_selection_requests`, `fee_heads`, `fee_structures`, `fee_structure_items`, `fee_policies`, `fee_concession_rules`, `fee_refund_rules`, `fee_accounts`, `student_fee_assignments`, `student_fee_items`, `fees_transactions`, `fees_logs`, `fee_adjustments`, `payment_refunds`, `fee_clearances`, `payment_reconciliations`, `rate_limit_buckets`, `fee_groups`, `fee_group_members`, `fee_invoices`, `fee_invoice_lines`, `fee_opening_balances`, `fee_advances`, `fee_scholarship_records`, `fee_settlement_batches`, `fee_misc_types`, `fee_ledger_masters`, `fee_misc_payments`, `student_fee_dues`, `fee_reminders`, `fee_late_waivers`, `chart_of_accounts`, `fee_head_gl_mappings`, `finance_accounting_periods` |
| `payment.py` (5) | `payments`, `payment_allocations`, `receipt_counters` (`series_key, institute_id, last_value`), `payment_receipts`, `gateway_webhook_events` |
| `fellowship.py` (2) | `fellowship_scheme_masters`, `student_fellowship_claims` |
| `letter.py` (1) | `generated_letters` (11+ outward certificate/notice types + QR `verification_token`) |
| `mobile.py` (1) | `mobile_screen_configs` |
| `chatbot.py` (3) | `faq_entries`, `chatbot_logs`, `chatbot_report_logs` (REQ-12 whitelist `.xlsx` export & escalation audit) |

---

## 3. Complete `deps.py` Guard Chain & Scope Helpers

1. **`get_current_token_payload`:** Reads `Authorization: Bearer` header OR `?token=` query param (for `<iframe src>` / `window.open` PDF downloads and SSE).
2. **`get_current_user`:** Allows `token_type in ("staff", "referee", "guide")`; blocks `"candidate"` (`403`). Auto-provisions a linked shadow `User(user_type="GUIDE")` when a `"guide"` token logs in without `guide.user_id`; binds `apply_rls_context`.
3. **3-Stage Progressive Guide Chain:**
   - `get_current_guide_allow_pending` (accepts `"guide"` or dual-role `"staff"` token, allows `must_change_password=True`)
   - `get_current_guide` (blocks `must_change_password == True` with `403 PASSWORD_CHANGE_REQUIRED`)
   - `get_current_guide_with_completed_profile` (blocks `not profile_completed` with `403 PROFILE_COMPLETION_REQUIRED`)
4. **`get_current_candidate` & `StudentOrCandidateContext`:** Authenticates active `Candidate`, binds `apply_rls_context`, and lazily backfills `PhDStudent` if `Student` exists.
5. **`PermissionChecker(module_code, action)` 5-Step Resolution:**
   - (1) `SUPER_ADMIN` → `True`
   - (2) `is_delegated_admin` → enforces `module_code in delegated_modules` (+ `HOST_PAGE_CHILD_PERMISSIONS` view host unlock & `USER_MANUALS` preservation)
   - (3) `UserPermissionOverride` → explicit per-user allow/deny **short-circuits** role & umbrella permissions
   - (4) `UserTypePermission` → explicit role matrix check (`view`, `add`, `edit`, `delete`, `approve`, `import`, `export`, `assign`)
   - (5) Legacy Umbrella Fallback → **strictly skipped** when `module.is_high_risk == True` (`11` high-risk modules never inherit from parent umbrellas!).
6. **`resolve_institute_scope`, `require_institute_scope` & `ensure_in_scope`:**
   - `ensure_in_scope(scope, entity.institute_id)` raises **`404 Not Found` (anti-enumeration, never `403`)** when a tenant user probes another institute's UUID.
   - `resolve_user_data_scope(db, user)` transitively expands `department_id` + `allowed_department_ids` into `department_names`, parent `faculty_ids`, and child `stream_ids`.
