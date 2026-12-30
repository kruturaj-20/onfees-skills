# Ref 05 — OnFees 2027 Design System, `DejaVuSans` `₹` PDFs, QR Posters & Exports

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Starter Code:** [dynamic-forms-and-onfees2027-ui-pack.md](../templates/dynamic-forms-and-onfees2027-ui-pack.md) • [pdf-receipts-qr-posters-and-exports-pack.md](../templates/pdf-receipts-qr-posters-and-exports-pack.md)

---

## 1. OnFees 2027 Visual Design System (`frontend/src/index.css`)

Tailwind CSS v4 `@theme` tokens establish a crisp, high-trust institutional payment aesthetic without heavy shadows or marketing fluff:

| Token / Utility Class | Exact Value / CSS Rule | UI Usage Across Public & Admin Portals |
| :--- | :--- | :--- |
| `--color-emerald` / `--color-emerald-dark` | `#3C69B3` / `#2B5193` | Primary OnFees Cobalt Blue buttons, active borders, links, focus rings & prices. |
| `--color-stadium` | `#162F59` | Deep OnFees Navy `.kpl-admin-sidebar` (`180deg, #162F59 → #1E3E73`) & PDF headers. |
| `--color-gold` / `--color-onfees-green` | `#37B558` / `#289647` | Leaf Green verified badges, capacity fill bars, and active sidebar indicators. |
| `--color-ivory` / `--color-surface` / `--color-rule` | `#F5F8FC` / `#FFFFFF` / `#D6E0EE` | Cool Ice-White canvas, pure white cards, and crisp `1px` slate hairlines. |
| `--font-sans` / `--font-mono` (`.tabular-mono`) | `'Plus Jakarta Sans'` / `'JetBrains Mono'` | Self-hosted `@fontsource/*` (zero Google Fonts network leak); `tabular-nums` for `₹` amounts, phones & `#1201` receipts. |
| `.onfees-accent-bar` | `linear-gradient(90deg, #3C69B3 0%, #3C69B3 72%, #37B558 72%, #37B558 100%)` | Signature `4px` 72%/28% Blue-Green top accent bar on every division, form & receipt card. |
| `.kpl-table-container` (`@container`) | `@container (width < 760px)` stacked `data-label` cards | Desktop sticky-header ledger table that auto-reflows into labeled mobile cards with zero duplicate JSX. |
| `.kpl-dialog` & `.kpl-drawer` | Native `<dialog>` (`showModal()`, `::backdrop`) | Top-layer focus-trapped `AdminModalDialog` (`md`/`lg`/`2xl`/`studio` `max-w-6xl`) and slide-over Player Dossier drawer. |

---

## 2. Frontend Route Topology, Public Checkout UX & `max-w-[1360px]` Admin Ledger

### Complete React 19 Route & Component Map (`App.tsx`)

| Route Path | Page Component | Key UX & State Capabilities |
| :--- | :--- | :--- |
| `/` | `HomePage.tsx` | Decluttered `4+1` division grid + `show_on_home` dynamic events + `15s` auto-polling `InlineCapacityBar` + 8-point `RegistrationGuidelinesCard`. |
| `/register/:category` | `RegisterRouteResolver.tsx` | Resolves reserved KPL division slugs (`men`, `women`, `boys`, `girls`, `senior-citizen`) to `RegisterPage.tsx` and any custom `public_slug` to `DynamicFormPortalPage.tsx`. |
| `/register/success/:uuid` | `SuccessPage.tsx` | Displays `Receipt No. #1201`, `Serial No. #N`, `15m` signed PDF download button, and `mobile_last4` unlock / `/recover` CTA when token expires. |
| `/register/form-success/:uuid` | `DynamicFormSuccessPage.tsx` | Displays `REG-YYYY-XXXXXX` code, paid/free `Receipt No.`, PDF download, and persistent `Register Another Participant` CTA. |
| `/recover` | `RecoverReceiptPage.tsx` | Unified `<optgroup>` selector across KPL divisions (`mobile + flat_no`) and published forms (`mobile + applicant_name`) + `?payment=pending` banner. |
| `/admin` | `AdminDashboardPage.tsx` | Treasury summary + per-division fee/cap/schedule editor + WhatsApp share + `localhost`-guarded A4 QR Poster download. |
| `/admin/forms` & `/:id/registrations` | `AdminFormsPage.tsx` | Side-by-side Split-Studio Form Builder (`FormSectionsToggleEditor` + `CustomFieldsBuilder` + live `DynamicFormRenderer`) + per-form ledger & exports. |
| `/admin/registrations` | `AdminRegistrationsPage.tsx` | `max-w-[1360px]` 7-column ledger: 4-card interactive KPI strip, segmented tabs, `280ms` debounced search, photo review pills, Walk-In modal & `<dialog>` Dossier. |
| `/admin/payments` & `/payment-engine` | `AdminPaymentsPage.tsx` / `AdminPaymentEnginePage.tsx` | Masked `AES-256-GCM` Bank Vault (`POST /bank-reveal`), Option 4-B sub-merchant routing (`ORGANIZER` vs `PLATFORM_CONVENIENCE`), and live S2S `reconcile`. |

- **Single-Page `RegistrationFormShell.tsx` & Smart Field Hiding (`RegisterPage.tsx`):** Continuous scrolling stepped section cards (`01..05`) with sticky right summary rail (`lg:grid-cols-[minmax(0,1fr)_292px]`), `sessionStorage` per-slug draft persistence (cleared on submit), and DOM-ordered smooth scroll-to-first-error focus routing. Hides redundant `Gender` inputs on gendered categories (keeping `Gender` on `senior-citizen`), isolates `Standard (5–10)`, `Parent / Guardian Details`, and `ChildIdCardUpload` strictly to `boys` & `girls`, and maps seed division names to display titles (`Men's Premier`, `Women's Premier`, `Junior Boys`, `Junior Girls`, `Senior Legends`) unless customized by Admin.
- **Signature Micro-UX Components (`PhoneInputField`, `TshirtSizeInfoButton`, `FormShareControls`, `MockCheckoutPanel`, `SuccessPage`):**
  - `PhoneInputField.tsx`: `+91` tabular prefix, `onPaste` pre-sanitizer (prevents `maxLength={10}` truncating `+91...` pastes), `220ms` debounced `/phone/check` with `checkSeqRef` stale-response guard, green `Available` pill, and polite `aria-live` status.
  - `TshirtSizeInfoButton.tsx`: Hover/tap `18×18px` `i` popover displaying Chest & Length inches (`Adults S=36/26 .. XXL=44/30`, `Kids 24=24/18 .. 34=34/25` + recommended age) for the currently selected size.
  - `FormShareControls.tsx`: Accessible Copy Link (keeps focus, places `role="status"` live region outside `<button>`, appends `\u00A0` on repeat clicks so VoiceOver re-announces), native `navigator.share()` with `<dialog>` fallback, `wa.me` WhatsApp share, and `mailto:`.
  - `MockCheckoutPanel.tsx` & `PaymentGatewayWidgets.tsx`: `<dialog>` 2-pane simulator (`method`, `upi-collect`, `card-otp`, `netbanking-auth`, `processing`) with deterministic `21×21` FNV-1a SVG `SimulatedUpiQr` (zero external images), card network detection (`Visa`/`Mastercard`/`RuPay`/`Amex`), `one-time-code` 6-digit OTP (`123456` demo / `000000` decline), and real `/payments/mock-sign` SHA-512 verification.
  - `SuccessPage.tsx` & `AdminRegistrationsPage.tsx`: `SuccessPage` auto-downloads the receipt PDF **once** per UUID (`sessionStorage` guard prevents reload spam); `AdminRegistrationsPage` includes a top switcher dropdown (`KPL League` ↔ any `PublishedForm`) and a 1-click `photo_needs_review` filter chip.
- **Zero-Float `PaymentModeSelector.tsx`:** Parses `GET /api/v1/payments/fee-config` decimal strings via `parseDecimalHundredths()` (`format.ts`), rendering live `Base Entry Fee + Convenience Fee + 18% GST = Total Payable` cards (`UPI`, `Debit Card`, `Credit Card`, `NetBanking`) matching `fee_engine.py` to the exact paisa.
- **Reusable Brand Lockup (`PoweredByOnFees.tsx`):** Aspect-locked official OnFees horizontal logo + trust footer (`Instant Official PDF Receipt • Powered by OnFees`) shared across public cards, modals, masthead, admin sidebar, and PDFs.

---

## 3. Bundled `DejaVuSans` `₹` 1-Page A4 Receipts & `localhost`-Guarded QR Posters

Standard PDF Type-1 fonts (`Helvetica`) lack `U+20B9` (`₹`), rendering black tofu squares. `pdf_fonts.py` registers bundled `DejaVuSans.ttf`, `DejaVuSans-Bold.ttf`, and `DejaVuSansMono.ttf` idempotently:

1. **1-Page Dual-Zone A4 Official Receipt (`pdf_receipt.py` & `pdf_form_receipt.py`):**
   - **Top Half — Official Registration Form:** OnFees Blue/Green accent bar, aspect-preserved `logo.png`, league header, right-aligned `4:5` (`29×36.25 mm`) LANCZOS player portrait, `Serial No. #N` pill, 2-column player/jersey/cricket grid (plus conditional Father/Mother row on minors), and DPDP consent version stamp.
   - **Dashed Cut Rule + Bottom Half — Physical Kalpataru Receipt-Book Replica:** Cream `#FAFBFD` voucher box (`#2B5193` double border), horizontally condensed (`scale(0.78, 1.0)`) `"KALPATARU AURA BOX CRICKET LEAGUE 2027"`, red `#C81E1E` sequential `Receipt No. 1201`, IST date, underlined resident/flat/division fill-ins, `paise_to_rupees_in_words()` (`number_words.py` Indian `Crore`/`Lakh`/`Thousand` phrasing: `"Rupees One Thousand Only"`), bordered `₹ 1,000/-` box, Convenience + `18%` GST footnote, and `"Authorised Committee"` stamp. Guaranteed `len(pages) == 1` even with 80-char uppercase names.
2. **A4 Notice-Board QR Poster (`pdf_poster.py` & `localhost` Guard):**
   - Generates high-redundancy `qrcode` (`ERROR_CORRECT_H` `30%` recovery, `border=4` quiet zone) pointing to `{PUBLIC_BASE_URL}/register/{slug}`.
   - `GET /api/v1/admin/dashboard` computes `is_localhost_url` (`localhost` / `127.0.0.1`). When `true`, `AdminDashboardPage` and `FormShareControls` display a prominent warning banner preventing admins from printing dead `localhost` QR posters onto physical tower notice boards.

---

## 4. Formula-Safe CSV & Photo-Embedded Pure-Python `.xlsx` Exports

| Export Endpoint / Format | Generator (`backend/app/services/`) | Production Formatting & Security Details |
| :--- | :--- | :--- |
| **`registrations.csv`** (`text/csv; charset=utf-8`) | `csv_export.py` | Prepends UTF-8 BOM (`\ufeff`) for Windows Excel `₹` support; `sanitize_csv_cell()` checks `val.lstrip(" ")` and prefixes `'` before `=`, `+`, `-`, `@`, `\t`, `\r` (neutralizing DDE formulas & `'+9198...`). |
| **`registrations.xlsx`** (`spreadsheetml.sheet`) | `list_exports.py` (stdlib `zipfile` ECMA-376) | Zero `openpyxl` dependency! Writes `[Content_Types].xml`, `xl/styles.xml`, `xl/worksheets/sheet1.xml`, `xl/drawings/drawing1.xml`, and `xl/media/photo_*.jpg` (`64×80 px` `4:5` thumbnails anchored at `609600×762000 EMU` in `58pt` rows) + clickable `Photo URL` `<hyperlinks>`. |
| **`registrations.pdf`** (`application/pdf`, Landscape A4) | `list_exports.py` (`ReportLab` Platypus) | Auction/committee roster table (`repeatRows=1`) with embedded `26×32.5 pt` `4:5` player portraits and two-pass `_NumberedLandscapeCanvas` `"Page X of Y • Powered by OnFees"` footers. |
