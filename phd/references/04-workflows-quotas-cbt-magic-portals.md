# Reference 04 — PRN Engines, 3-Pool Guide Quotas, 4-Branch Merit, CBT/Parser, SGPA, Shodhganga/Shodhgangotri, Chat & Wave 6 Referee/Viva

> **Parser, Similarity & Malware Code:** Copy exact regexes and functions from [Template Pack G — Biometrics, Question Parser & Similarity](./../templates/biometrics-question-parser-and-e2e-pack.md).

---

## 1. All 4 PRN / Enrollment Generators & 4-Branch UGC `70:30` Merit Engine

### 4 PRN Generation Paths
1. **Merit Finalization (`admission_finalization_service.py`):** `KBCNMU-PRN-2026-{seq:04d}` + `KBCNMU/PHD-REG/2026/{seq:04d}` (`5`-year validity tenure `enrolled_date + 5*365.25d`), gated on Guide consent + `₹25,000` Coursework Fee (`₹5k` Reg + `₹15k` Tuition + `₹5k` Deposit), upgrading `MERIT-{app_no}` rows in place.
2. **Direct Fee-Payment Conversion (`payment_service.py`):** Serialized via PostgreSQL transaction advisory lock `SELECT pg_advisory_xact_lock(hashtext('prn:' || inst || ':' || year || ':' || dept3))` → `PHD/{year}/{DEPT3}/{seq:04d}`.
3. **Admin Manual Promotion (`admissions.py`):** `PHD-PRN-{YYYY}-{MMDDHHMMSS}-{HEX4}` (checks both `PhDStudent` and `converted_student_id`).
4. **Legacy Auto-Heal (`deps.py`):** `PRN-{year}-{rand5}` (or `PRN-PROV-{cand_id[:10]}` pre-PRN chat).

### RAC 30-Mark Defense, 4-Branch `70:30` Merit & Multi-Round Virtual Seat Simulation
- **RAC Scoring (`rac_merit_service.py`):** 3 rubrics × 10 marks = `30` (`research_aptitude`, `subject_knowledge`, `proposal_defense`); auto-locks on submit; unlock requires `>=5`-char reason in `RacInterviewScoreAuditLog`.
- **4-Branch Composite Score (`100` Max):**
  1. `VERIFIED_DIRECT` Fellowship (`direct_admission=True`): `70 + 30 = 100.0`.
  2. Route A (`PET`): `round((pet_raw / 100) * 70, 2) + interview_30`.
  3. Route B Score-less Fellowship (UGC Cl. 5.2(i) 100% Viva): `round((interview_30 / 30) * 100, 2)`.
  4. Route B National Exam Score: clamps raw score to `[50, 100]` (default `84.0`) → `round((raw / 100) * 70, 2) + interview_30`.
- **4-Tier Tie-Breaker & Waterfall:** Sort `(-composite_score, -entrance_scaled_score, -pg_percentage, dob_asc)` (older DOB wins); waterfall matches Choice 1 → Choice 2 → Choice 3 → Stream Pool (`matched_preference_tier=0`) → `WAITLISTED`.
- **Multi-Round Merit Lists (`merit_list_management_service.py`):** `DRAFT` lists simulate capacity in memory without touching `Guide.current_assigned_seats`; `PUBLISHED` deducts live seats & sets `joining_due_date`; `WITHDRAWN` restores seats; `include_previous_lists=True` carries forward waitlisted candidates.

---

## 2. 3-Pool Guide Capacity, `"1+1"` Quota Rule, Deadlock-Free Locking & Pre-Allocation PII Masking

- **3 Segregated Capacity Pools (`guide_capacity_engine.py`):**
  - **Regular Pool (`8 / 6 / 4`):** `regular_used = primary_regular + (co_guide_used if count_coguide_toward_main_limit else 0)` (default `True`, UGC Cl. 6.3).
  - **Co-Guide Cap:** Default `<= 2`; cross-department co-guides require `interdisciplinary_approval_ref` (RRC + Pro-VC).
  - **Supernumerary International Pool (`0..2`):** Requires Guide opt-in + Admin approval; strictly isolated from Regular seats!
  - **Seat Release (`seat_release_stage`):** Configurable between `FINAL_THESIS_ACCEPTED` (default) vs `DEGREE_AWARDED`.
- **`"1+1"` Semester Self-Service Quota Rule (`guides.py`):** Guides may self-adjust `max_scholars` within `[active_scholars, statutory_cap]` at most **2 times per `AcademicSession`** (`INITIAL_DECLARATION` + 1 `GUIDE_REVISION` in `GuideCapacityPeriod`); further or above-cap changes require `GuideQuotaRequest`. Lowering caps or unmapping streams runs a **Pre-Update Impact Check** (`REQ-11`).
- **2-Tier Mutual-Consent Guide Requests (`guide_request_service.py`):** `PENDING` → `GUIDE_ACCEPTED` (provisional) → Admin `APPROVED` (creates `GuideAllocation` and **atomically marks all competing requests `TAKEN_BACK`**). While `status != "APPROVED"`, candidate Aadhaar/PAN, DOB, addresses, and ID docs are **redacted** (`XXXX-XXXX-1234`) from the guide!
- **Deadlock-Free Lock Order & 12-Category Matrix (`allocations.py`, `guide_seat_matrix.py`):** Bulk allocations ALWAYS lock `Student` rows ordered by `CAST(id AS VARCHAR)` **first**, then `Guide` rows ordered by `CAST(id AS VARCHAR)`. `GuideSeatMatrix` enforces `sum(12_category_seats) <= approved_total_seats <= guide.max_scholars`.

---

## 3. Deterministic CBT Shuffling, `.docx` Parser, Physical OMR Booklets & 12-Credit UGC SGPA

- **PET CBT (`pet_exam_service.py`, `question_papers.py`):**
  - Deterministic per-candidate shuffle `random.Random(f"{cand.id}:{cycle_id}")` (refresh-safe!), `7200s` timer, `tab_switch_count` anti-cheat, cutoffs `50%` Gen / `45%` Res.
  - SHA-256 Devanagari-aware stem deduplication (`compute_question_hash`), stratified Easy/Medium/Hard randomizer with answer-tracking option shuffler, rolling 20-version history, `.docx`/`.pdf` regex parser + zero-dep `zipfile` OpenXML `.docx` fallback, and 6-section ReportLab Exam Booklet PDF (`NumberedCanvas` `"Page X of Y"`, 6-digit seat grid, optional green Answer Key, and 4-column OMR bubble sheet).
- **Coursework Calendar & Exact 12-Credit UGC SGPA (`coursework_rules.py`, `coursework_service.py`):**
  - Calendar skips weekly offs/holidays (`auto_min_present = math.ceil(total_days * 0.80)`; 7-day workshop default `6/7 = 85.7%`), same-day-only student self-attendance, midnight `ABSENT` sweep, capacity-capped Electives & Sub-Batches, Paper III Guide Course + 2 Seminars, and 3-Year Sequence Reports.
  - **Two-Paper Exam & 10-Point Grade Scale:** Requires `>= 40%` (`20/50`) per paper AND `>= 55%` Gen / `50%` Res aggregate. Grades: `>=90 O(10)`, `>=80 A+(9)`, `>=70 A(8)`, `>=60 B+(7)`, `>=55 B(6)`, `>=50 (Reserved only) C(5)`, else `F(0)`.
  - **SGPA Formula:** `CW-101` (`4cr`: `(paper1 + seminar)/75 * 100`), `CW-102` (`4cr`: `(paper2 + assignment)/75 * 100`), `CW-103` (`4cr` MOOC: `max(75.0, (c101 + c102)/2)`); `SGPA = round((4*gp1 + 4*gp2 + 4*gp3) / 12, 2)`.

---

## 4. Shodhganga/Shodhgangotri, Pre-Viva, Two-Stage Thesis, Wave 6 Referee (`5+5`) & Supervision Chat

- **RRC & Shodhgangotri `.zip` (`shodhganga_service.py`, `shodhgangotri_package_service.py`):**
  - Hybrid similarity `round((0.5 * Jaccard + 0.5 * SequenceMatcher) * 100, 1)` (`<25% ORIGINAL` required for RRC approval, which anchors the 6-month RAC clock).
  - Generates `Shodhgangotri_Deposit_Pack_{PRN}.zip` containing `01_Dublin_Core_Metadata.xml` (`mar`/`eng`) + 3 A4 PDFs, using `to_inflibnet_sentence_case` (preserving Devanagari & technical acronyms).
- **6-Month RAC & Pre-Viva (`rac_progress_service.py`, `synopsis_service.py`):**
  - Period 1–6 checklist (`PUBLICATION_PROOF` required in `>=4`, `SLIDES` in `>=5`); 3-tier Guide → `REFEREE` Committee Member → RAC Desk review; Pre-Viva max `2` attempts on a 4-part `100`-mark rubric (`pass >= 50`), starting the **90-day post-Pre-Viva clock** (`thesis_eligible_after`).
- **Dual-Ready Chat & 180-Day Cert (`supervision_chat_service.py`):**
  - `POLLING` short-circuits `after_seq >= message_count` in `O(1)` (`0` message scans); dormant `SSE` uses `asyncio.Queue` + `pg_notify('supervision_chat', ...)`; blocks `MZ`/`ELF`/`EICAR` malware uploads; DB trigger `trg_prevent_supervision_chat_delete` blocks hard/soft deletes; 180 verified working days unlock `WORKING_180_DAYS_CERTIFICATE`.
- **Two-Stage Thesis, OTP & Wave 6 Referee Consensus (`thesis_workflow_service.py`, `referee_viva_wave6_service.py`):**
  - 6-digit `SubmissionEmailOtp` (`10m` TTL, `30s` cooldown, `6/hr` cap); UGC 2018 plagiarism `LEVEL_0` (`<10%`); Stage A (`ThesisDraftVersion` `<=10`, **hard-blocked `403` from Referees**) → Stage B (`ThesisFinalVersion` `<=5`), sanitized via `pypdf` (`/Author = "REDACTED_DOUBLE_BLIND"`).
  - **Referee Master (`~50/subject`) & `5+5` Panel:** Guide nominates `5` Within-MH + `5` Outside-MH (`max 1` VC/Pro-VC, `is_appointed` masked from Guide); VC appoints `3..5` active + `0..2` ranked fallbacks (`secrets.token_urlsafe(32)` **90-day** magic links + auto-provisioned `REFEREE` `User` + **auto-promotion of next fallback** on decline).
  - **Consensus Matrix:** For `3..5` examiners: all `A/B` → `UNANIMOUS_ACCEPTANCE`; `>50% A/B` & `<=1 D` → `MAJORITY_ACCEPTANCE`; `>=2 D` → `REJECTED`; `>=2 C` → `MAJOR_REVISION_REQUIRED`. (For `2` examiners: `1 A/B + 1 D` → `SPLIT_VERDICT_3RD_REFEREE_REQUIRED`.)
  - Compiles locked `GuideThesisEvaluationReport` + External Reports into **`38°` watermarked Combined Final Viva File PDF**; `DEGREE_AWARDED` issues degree certificate and decrements Guide seat count.
- **26-Stage / 9-Phase Reverse-Precedence Tracker (`student_tracker_service.py`):** Evaluates Phase 9 (`AWARDED`) down to Phase 1 (`DRAFT`), masking referee names unless caller has explicit `EXAMINER_CONFIDENTIAL:view` and logging `VIEW_STUDENT_DETAIL`.
