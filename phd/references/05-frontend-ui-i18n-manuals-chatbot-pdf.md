# Reference 05 — Frontend Router/Session Engine, Bilingual `WholeSiteTranslator`, HarfBuzz PDFs, 11 Official Letters, Manuals & Chatbot `.xlsx` Engine

> **Starter Code:** Copy `WholeSiteTranslator.tsx`, `wholeSiteMarathiDictionary` 5-stage pipeline, `numericInput.ts`, `chartFormat.ts`, `textCapitalize.ts`, and `api.ts` from [Template Pack C — Frontend Core & i18n](./../templates/frontend-core-and-i18n-pack.md).

---

## 1. Universal Hash/`CustomEvent` Router, 15-Min Idle Guard & Precision Helpers

1. **Universal State + `#hash`/Pathname + `prpms:navigate` Router (`App.tsx`):**
   - Instead of `<BrowserRouter>`, `App.tsx` intercepts `/verify-letter/([a-f0-9]+)` and `/referee-portal/([^/?#]+)` directly, syncs `#<view>` via `popstate` + `hashchange`, and listens for `CustomEvent('prpms:navigate')` so Chatbot pills and User Manual buttons navigate cleanly from anywhere.
   - **`normalizeSafeView(rawView)`:** Maps 40+ legacy aliases AND translates views across roles (`'coursework'` ↔ `'coursework-desk'`, `'my-fees'` ↔ `'fee-dashboard'`, `'rrc-title'` ↔ `'rrc-desk'`, `'synopsis'` ↔ `'synopsis-desk'`, `'thesis-submission'` ↔ `'thesis-desk'`) so shared links never `403`!
   - **`resolveFirstPermittedStaffView(user)`:** Routes sub-role staff lacking `ADMISSION_HUB` directly to their first permitted workbench.
2. **Dual-Token Mutual Exclusion & 15-Minute Idle Auto-Logout (`AuthContext.tsx`):**
   - Logging into `onfees_token` (staff/guide/referee) purges `onfees_cand_token` (and vice-versa) so same-browser tabs never bleed identities.
   - Tracks passive user activity (`IDLE_TIMEOUT_MS = 15m`, `IDLE_WARNING_MS = 14m`): opens a `60s` `"Session Expiring"` countdown modal at `14m` and auto-purges tokens to `#public` at `15m`.
3. **Zero-Dependency Cross-Container FLIP + Keyboard DnD (`SortableSidebarList.tsx`):**
   - Module-level `CONTAINER_REGISTRY` (`section | group | leaf`), `3px` Pointer Capture threshold, Web Animations API FLIP (`180ms cubic-bezier(0.22, 1, 0.36, 1)`), `±260 px/s` edge auto-scroller, **`380ms` hover-to-auto-expand collapsed groups mid-drag**, and `Space`/Arrow cross-container keyboard focus handoff (`mergeSubsetOrder` preserves RBAC-hidden siblings; saved via `PATCH /api/auth/sidebar-preferences`).
4. **Essential Helpers (`src/lib/`):** `sanitizeNumericInput` + `formatApiErrorDetail` (prevents 422 `[object Object]`), Unicode `capitalizeFirstAlphabet`, `inr` / `inrShort` + 12 Recharts components (`ChartCard`, `CollectedVsBalanceDonut`, `GuideCapacityOverview`, `GuideRequestStatusPanel`, `MoneyLineChart`, `MoneyBarChart`, `HeadPieChart`, `AgingBarChart`, `CapacityBarChart`, `RequestFunnelChart`, `AffinityBarChart`), `PasswordInput.tsx` (`generateStrongPassword(14)` unambiguous charset), `StudentAvatar.tsx` (6-gradient deterministic hash initials + lightbox), `shodhgangaReportGenerator.ts` (client-side A4 similarity certificate + CSV), and WCAG 2.2 `useAccessibleFormValidation`.

---

## 2. React-Safe `WholeSiteTranslator` + 5-Stage Marathi Grammar Pipeline (`src/i18n/`)

- **`WholeSiteTranslator.tsx`:** Mutates `Text.data` and attributes (`placeholder`, `title`, `aria-label`, `data-col-label`) in-place via `WeakMap` + `requestAnimationFrame`-batched `MutationObserver` (zero DOM wrappers, zero React `removeChild` crashes!), skipping `<option>` without explicit `value`, code/mono blocks, and `[lang]` islands; listens for `prpms:marathi-overrides-updated` to apply live DB `UiTranslationOverride` edits without reload.
- **`wholeSiteMarathiDictionary.ts` (~2,450 Phrases + 5-Stage Deterministic Engine):**
  1. Skips PII/URLs/IDs (`PRN|CAND|TXN|INV|ORD|REC`) and formats dates/INR with **`mr-IN-u-nu-latn`** (Latin `0-9` digits).
  2. Checks runtime DB overrides → exact map → lowercase map.
  3. Strips & re-wraps numbering, bullets, and `(Optional)/(Required)/(Mandatory)`.
  4. Applies 65+ dynamic count/currency regexes + **English SVO → Marathi SOV verb-inversion templates** (`Download <X>` → `<X_mr> डाउनलोड करा`) + **Devanagari IME composition guard** (`isComposing || keyCode === 229`).
  5. Synthesizes multi-word compounds **only when 100% of tokens exist in `PHRASE_GLOSSARY`** so human names and titles are never mangled; verified in CI via `npm run check:i18n` (`check-i18n-keys.mjs`).

---

## 3. HarfBuzz Devanagari PDFs, 11 Outward Letter Types, 3-Tier QR Verify & 6-Format Exports

- **Unicode Shaping (`pdf_fonts.py` & `letter_pdf_generator.py`):** `TTFont("NotoSansDevanagari", ..., shapable=True)` + `clean_pdf()` XML entity escaper + `NumberedCanvas` two-pass `"Page X of Y"` + vector `QrCodeWidget` + `POST /api/letters/bulk-download` (`.zip` or merged `pypdf.PdfWriter` `.pdf`).
- **11 Official `GeneratedLetter` Outward Series (`letter_generation_service.py`):** `PROVISIONAL_ADMISSION`, `COURSEWORK_COMPLETION` (9-col SGPA card), `CONFIRMATION_OF_REGISTRATION`, `THESIS_SUBMISSION_RECEIPT`, `PRE_VIVA_DATE_NOTICE`, `PRE_VIVA_OUTCOME_LETTER`, `JOINT_EVALUATION_REPORT`, `FINAL_VIVA_COMMITTEE_DATE_LETTER`, `SYNOPSIS_PERMISSION_GRANT`, `PHD_DEGREE_AWARD`, `OFFICIAL_GRANT_CERTIFICATE`, plus `WORKING_180_DAYS_CERTIFICATE` and `APPLICATION_STUDENT_COPY` / `APPLICATION_UNIVERSITY_COPY`.
- **3-Tier Public QR Resolver (`GET /api/letters/verify/{token}`):** Resolves (1) `GeneratedLetter` token/outward no, (2) Scholar PRN / Enrollment / Reg No / App No, and (3) `PaymentReceipt.receipt_number` / `order_ref`.
- **Data Sovereignty Exports:** Supports **`.xlsx`**, **`.csv`** (UTF-8 BOM), **`.pdf`**, **`.sql`** (`CREATE TABLE + INSERT`), **`.json`**, and **Tally `.xml`**.

---

## 4. Zero-Dep SVG Swimlane Manuals & 7-Stage Grounded Chatbot + Custom `.xlsx` Builder

- **Interactive User Manuals (`features/user-manuals/`):** `UserManualFlowchart.tsx` renders zero-dependency interactive **SVG cubic-Bezier swimlane diagrams** (`55%–180%` zoom, drag-pan with `hypot > 4` click guard, Fullscreen API, 5 node types), `GoToPageButton.tsx` (3-state Cross-Role / Stage-Locked / Open Desk pill), and `coverageCheck.ts` validating 100% screen & flowchart link coverage.
- **Role-Isolated Grounded Chatbot & Whitelist `.xlsx` Engine (`chatbot_*.py` & `RoleChatbotWidget.tsx`):**
  - Derives role strictly server-side from JWT or non-consuming referee `magic_token` (`20 req/60s` rate limit); neutralizes hardcoded university names at load time.
  - **7-Stage NLP (`chatbot_nlp.py`):** Short follow-up anaphora resolution (`pudhe`, `why locked`) → Hinglish/Marathi script expansion → `0.82` fuzzy vocab match → **7 adversarial detectors** (`SQL_INJECTION`, `PROMPT_INJECTION`, `CREDENTIAL_EXFILTRATION`, `DATA_EXFILTRATION`, `DEANONYMIZATION_ATTEMPT`, `OUT_OF_SCOPE`, `PRIVILEGE_ABUSE`) → hybrid BM25/boundary retrieval (`×0.92` English fallback for Marathi) → **live DB state grounding** (real PRN, attendance %, quota, scrutiny remarks) + PII redaction.
  - **REQ-12 Whitelist Custom Excel Builder (`chatbot_report_service.py`):** Maps natural-language report prompts to **5 whitelisted ORM schemas** (`CANDIDATE_STATUS`, `SCRUTINY_SUMMARY`, `GUIDE_VACANT_SEATS`, `SCHOLAR_PROGRESS`, `FEE_COLLECTION_SUMMARY`), enforces `SENSITIVE_BLOCKED_PATTERNS` + RBAC `view + export` + `UserDataScope`, exports `.xlsx`, and provides an inline audited escalation remark flow (`ChatbotReportAuditLog`) when `NOT_AUTHORIZED`.
