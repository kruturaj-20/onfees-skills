# Reference 02 — Public Portals, Cycles, IST Disambiguation, Undertakings, Biometrics, Document AI, Scrutiny & Bulk Imports

> **Related Packs:** See [Reference 08 — Dynamic Form Builder](./08-dynamic-form-builder-and-wizard-engine.md), [Template Pack F — Form Builder](./../templates/dynamic-form-builder-pack.md), and [Template Pack G — Biometric Math & Malware Guards](./../templates/biometrics-question-parser-and-e2e-pack.md).

---

## 1. Privacy-First Public Portal, Cycles, IST Midnight Trick & Master Gazette

1. **Neutral Public Landing (`public_portal.py` & `PublicOpenRegistrationsPage.tsx`):**
   - Zero tenant names leaked at `/`; resolves `?ref=<urlsafe_base64>` or `?institute_code=<CODE>` while locking `GET /api/public/institutes` strictly to `SUPER_ADMIN` (`403` otherwise) and sanitizing internal draft badge strings.
2. **IST Microsecond Midnight Disambiguation (`admission_cycle_service.py`):**
   - Date-only `"YYYY-MM-DD"` expands to `00:00:00 IST` (start) or `23:59:59 IST` (end). If an admin explicitly enters `"YYYY-MM-DDT05:30:00+05:30"` (`= 00:00:00 UTC`), stamp `microsecond=1` so read-back never confuses an explicit `05:30 AM IST` cutoff with a legacy midnight-UTC date-only row!
   - Post-deadline write access remains enabled **only** if `CandidateEditPermission` (`status="ACTIVE"`, `expires_at >= now`) OR `scrutiny_status == "RESUBMISSION_REQUIRED"` (`resubmit_deadline >= now`) is active.
3. **Cycles, 12-Bucket Seat Matrix & 4-Sheet Master Gazette (`admission_cycles.py`, `admission_cycle_reports_service.py`):**
   - **`CycleDepartmentSeat` (`cycle_department_seats`):** 12 Maharashtra roster columns (`seats_open` 40%, `seats_sc` 13%, `seats_st` 7%, `seats_vj_a` 3%, `seats_nt_b` 2.5%, `seats_nt_c` 3.5%, `seats_nt_d` 2%, `seats_obc` 19%, `seats_sbc` 2%, `seats_sebc` 10%, `seats_ews_supernumerary` +10%, `seats_pwd_horizontal` 5%).
   - **`ExemptionTypeConfig` (`exemption_types_config`):** Seeds 9 statutory qualifying exams (`UGC_NET_JRF`, `UGC_NET_CAT2/3`, `CSIR_NET_JRF`, `MH_SET`, `GATE`, `GPAT`, `MPHIL`, `TEACHER`) with `validity_years`, `merit_calc_mode` (`SCORE_70_VIVA_30 | VIVA_100_PERCENT`), and 3-tier `guide_allocation_mode` override (`DIRECT_ALLOTMENT | PREFERENCE_WATERFALL | MUTUAL_CONSENT_REQUEST`).
   - Soft-deleting an empty inactive cycle renames `cycle_code` to `{code}__deleted_{id[:8]}` so the code can be reused immediately; `compute_bulk_cycle_totals` aggregates in 3 `O(1)` SQL queries (including `cycle_id="ALL"` `ALL_BATCHES` mode); `/reports-export/master-excel` exports a **4-tab University Gazette `.xlsx`**.
4. **Master Deletion Impact Analyzer (`masters.py`):** `GET /api/masters/{department|stream|faculty}/{id}/impact` counts downstream references across applications, students, guides, and staff, blocking `DELETE` (`400`) when `in_use == True`.

---

## 2. Versioned Bilingual Undertakings (`undertaking_service.py` & `UndertakingTemplatesManager.tsx`)

- **Schema (`UndertakingTemplate` in `models/admission.py`):** `version_no`, `title_en`, `title_mr`, `body_text_en`, `body_text_mr`, `clauses_json` (4 default UGC 2022 / MPUA 2016 / Anti-Ragging 2009 clauses), `require_signed_upload`, `require_otp_esign`, `require_antiragging_ref`, `require_antiragging_pdf`.
- **5-Level Specificity Cascade:** `(institute, form, cycle)` → `(institute, form)` → `(institute, cycle)` → `(institute, NULL, NULL)` → Built-in v1 defaults.
- **XSS Sanitizer + Immutable `v(N+1)` + 4-Tier EN↔MR Auto-Translator:** `sanitize_undertaking_text` strips `<script|iframe|object|embed|style|link|meta|form|input|button>`, `on*=`, and `javascript:`. Publishing increments `version_no + 1` without mutating accepted `AdmissionApplication.undertaking_snapshot_json` records. `POST /api/undertakings/translate` cascades `statutory_exact` → `google_gtx` → `mymemory` → 38-pair `offline_glossary` (512-LRU cache), paired in React with `420ms` debounce + `focusedInputIdRef` guard so active user typing is never overwritten.

---

## 3. Client-Side MediaPipe WASM Biometrics (`FaceVerificationPhotoUpload.tsx` & `SignatureVerificationUpload.tsx`)

- **5 Self-Hosted Models (`/public/mediapipe/`):** `blaze_face_short_range`, `face_landmarker`, `hand_landmarker`, `efficientdet_lite0`, `selfie_segmenter` (initialized sequentially!).
- **Exact Photo Pipeline (see math in [Template Pack G](./../templates/biometrics-question-parser-and-e2e-pack.md)):**
  - Multi-scale `FaceDetector` + `FaceLandmarker` across full frame + 3 zoomed sub-crops (`IoU >= 0.22` dedup) requiring `faceCount === 1`, height `22%–82%`, score `>= 0.62`.
  - 4×4 matrix Euler angles (`|pitch| <= 18°`, `|yaw| <= 15°`, `|roll| <= 12°`), ear symmetry `>= 0.5`, blink `< 0.5`, dual mouth-closed check, BT.601 luma `45–220`, 4-neighbor Laplacian variance `>= 25`.
  - `0°/90°/270°` `HandLandmarker` palm-span blocker, `EfficientDet-Lite0` 12-object blocker + turned-back `'person'` bystander counter, and **beard-safe mask/sunglasses/side-shadow check** (sampling `noseTip L[1]` so beards on `L[13,14]` never false-positive as face masks!).
  - **AI Passport Background Studio:** `420×540` (`3.5×4.5 cm`) crop + `ImageSegmenter` with Hermite `smoothstep(0.30, 0.70)` hair feathering and instant `CachedMask` re-tinting (`#FFFFFF`, `#E6F2FF`, `#F4F6F9`, `ORIGINAL`).
- **Blue-Pen-Safe Signature Validator (`400×180`):** Requires `0` faces, `>= 62%` light background, `<= 18%` colorful pixels (**explicitly exempting blue ballpoint pen ink** `b > r + 20 && b > g + 10 && y < 175`), ink density `[0.25%, 28%]`, and gradient edge sharpness `>= 0.12`.

---

## 4. Document AI, Scrutiny Queue, Dual Frozen Snapshots & Audited Edit-Unlock

1. **Document AI (`document_ai_service.py`):** `pypdf` (first 15 pages) + `Pillow` grayscale `ImageStat.Stat(gray).stddev[0]` (`width/height < 250` or `stddev < 6.0` flags blank/washed-out `LOW_QUALITY` scans) + optional `pytesseract`; classifies 6 doc types (`MARKSHEET_OR_TRANSCRIPT` and `DEGREE_CERTIFICATE` treated as mutually compatible) and cross-checks candidate name tokens, Marathi/English caste aliases, qualifying exam codes, and `ApplicantEducationRecord.passing_year`.
2. **Scrutiny Gate, Actions & 3-Sheet Export (`admissions.py`):**
   - Hard-blocks scrutiny review unless `payment_status in ("PAID", "NOT_REQUIRED", "EXEMPTED", "WAIVED")` (and `handle_fee_reversal_or_refund` reverts pre-scrutiny refunded apps back to `PAYMENT_PENDING`!).
   - Supports `APPROVE`, `RESUBMIT_REQUIRED` (creates `ACTIVE` `CandidateEditPermission` + `resubmit_deadline`; auto-flips to `RESUBMISSION_RECEIVED` once all flagged docs are re-uploaded via versioned `ApplicantDocument` chains), `downgrade-to-pet`, soft-remove/restore, and a **3-Sheet Master Scrutiny `.xlsx`** (`87` + `16` + `15` columns).
   - Field-level edits under an unlock permission log `old_value_json -> new_value_json` in `CandidateEditAuditLog`.
3. **Dual Frozen Scrutiny Copy PDFs (`scrutiny_copy_service.py`):**
   - `ApplicationScrutinySnapshot` (`version_no + 1`, `sha256_hash`) in 4 themes (`MODERN`, `CLASSIC`, `MINIMAL`, `HERITAGE`): `STUDENT_COPY` (masks officer names by default) vs `SCRUTINY_UNIVERSITY_COPY`-gated `UNIVERSITY_COPY` (`32°` diagonal watermark, verifier stamps, undertaking IP, unlock history, and signature blocks).

---

## 5. SHA-256 Controlled Bulk Import Engine (`bulk_imports.py` & `ControlledBulkImportModal.tsx`)

- Covers `DEPARTMENTS`, `STREAMS`, `FACULTIES`, `EMPLOYEES`, `GUIDES`, `CANDIDATE_LOGINS`, `REFEREE_MASTER`.
- Computes `ImportBatch.file_sha256` on upload (blocking accidental duplicate file re-uploads with `409` unless `allow_duplicate_retry=True`), locks batch `.with_for_update()` on `/confirm`, supports **`ALL_OR_NOTHING` vs `VALID_ONLY`** `import_policy`, and downloads crimson-highlighted `.xlsx` row error reports.
