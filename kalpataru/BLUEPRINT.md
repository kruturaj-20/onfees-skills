# OnFees Kalpataru Blueprint — Event, Tournament, Club & Public Fee-Checkout Portal Kit

> **Parent Skill:** [../SKILL.md](../SKILL.md) • **Dedicated Payments Master:** [../payments/BLUEPRINT.md](../payments/BLUEPRINT.md) • **Source Architecture:** OnFees Kalpataru Aura Box Cricket League (`KPL 2026 / 2027`) Production Portal

This sub-blueprint captures **100% of the production architecture, 21 PostgreSQL tables (`20` Alembic migrations `0001..0020`), modular Easebuzz + Convenience-Fee/18%-GST + Option 4-B Sub-Merchant Split Payment Engine, Runtime Mock/Beta/Production Switcher with Beta/Prod Key Isolation, Unified PT + Sub-Order Sync (`pt_sync.py`), Dedicated `surl`/`furl` + `PaymentStatusPage`, 3-model offline CPU ONNX Photo KYC & perceptual `dHash` duplicate blocker, AES-256-GCM Child ID & Treasury Bank Vault, Dynamic Form Studio, Family-Safe Mobile Uniqueness, OnFees 2027 Design System, `DejaVuSans` `₹` Entry-Fee-Only PDFs/QR Posters, pure-Python `.xlsx` photo-embedded exports, and 10 real production postmortems**—along with **6 drop-in copy-paste starter code packs** to scaffold any high-traffic public registration, tournament, fest, club membership, or fee-collection portal in a clean directory.

---

## 1. Exact Production Tech Stack ("What We Use & Why")

### Backend (`/backend`)
| Layer | Packages / Tools Used | Why & How We Use It |
| :--- | :--- | :--- |
| **API & Async Runtime** | `Python 3.12+`, `FastAPI 0.115`, `Uvicorn 0.34`, `python-multipart` | Modular async monolith: 10 domain routers (`routers/*.py`), 14 domain services (`services/*.py`), isolated `payment_engine/` package (incl. `pt_sync.py`), and pure-ASGI `StreamingBodyLimitMiddleware` (`1 MB` JSON / `10 MB` multipart). |
| **Database & ORM** | `PostgreSQL 16`, `SQLAlchemy[asyncio] 2.0.38`, `asyncpg 0.30`, `Alembic 1.14` | `AsyncSession` (`pool_pre_ping=True`), integer-paise columns (`BigInteger`/`Integer`), `SELECT ... FOR UPDATE` row locks on `counters` & `registrations`, partial unique indexes (`WHERE payment_status = 'PAID'`), and `JSONB` dynamic form schemas. |
| **Validation & Config** | `Pydantic 2.10`, `pydantic-settings 2.8` | Strict input normalization, `APP_ENV` (`development` / `staging` / `production` / `test`) fail-fast startup validators, and isolated `EASEBUZZ_BETA_*` vs `EASEBUZZ_PROD_*` credentials (`get_easebuzz_credentials()`). |
| **Auth, Crypto & Rate Limit** | `argon2-cffi 23.1`, `PyJWT 2.10` (`HS256`), `cryptography 44.0`, `slowapi 0.1.9` | Constant-time Argon2id (`m=64MB, t=3, p=2`), `HttpOnly` + `SameSite=Strict` admin JWT + `hmac.compare_digest` `X-CSRF-Token` + `Origin`/`Referer`/`Sec-Fetch-Site` guard, DB-backed multi-worker lockouts (`security_rate_events`), and `HKDF-SHA256` + `AES-256-GCM` Bank & Child-ID Vault. |
| **PDFs, QR & Exports** | `reportlab 4.3`, `qrcode[pil] 8.0`, `pypdf 5.3`, stdlib `zipfile`/`csv` | Bundled `DejaVuSans` TTFs for crisp `₹` (`U+20B9`), 1-page A4 physical-replica entry-fee-only receipts (`eef1994`) with 4:5 portrait, `ERROR_CORRECT_H` A4 QR posters, formula-safe UTF-8-BOM CSVs, and pure-Python ECMA-376 `.xlsx` rosters with embedded 64×80 JPEG thumbnails. |

### Frontend (`/frontend`)
| Layer | Packages / Tools Used | Why & How We Use It |
| :--- | :--- | :--- |
| **Core SPA & Build** | `React 19`, `TypeScript 5.7`, `Vite 6.2`, `react-router-dom 7.2` | Public 1-page registration shell + `/register/payment-status` (`PaymentStatusPage`) + `/recover` self-service receipt desk + `/admin/*` Committee Console (`AdminPaymentsPage`, `AdminPaymentEnginePage`), with `RegisterRouteResolver` unifying KPL category slugs and dynamic form `public_slug` routes. |
| **Styling & Typography** | `Tailwind CSS 4.0` (`@tailwindcss/vite`), `@fontsource/plus-jakarta-sans`, `@fontsource/jetbrains-mono` | OnFees 2027 Cobalt Blue (`#3C69B3`) + Deep Navy (`#162F59`) + Leaf Green (`#37B558`) + Ice White (`#F5F8FC`) palette, `.tabular-mono` paise/receipt figures, `@container` responsive tables, and native `<dialog>` modals/drawers. |
| **Data, Forms & Compression** | `@tanstack/react-query 5.66`, `react-hook-form 7.54`, `zod 3.24` | `15s` auto-polling live capacity meters, `sessionStorage` per-slug draft persistence, zero-float `parseDecimalHundredths` fee previews, host-allowlisted `redirectToEasebuzzCheckout`, and `createImageBitmap` client-side auto-downscaling (`>3.5 MB` → `1800px` JPEG). |

### Offline ONNX Vision AI (`backend/app/assets/models/`)
| Bundled Model | Runtime & Footprint | Production Verification Role |
| :--- | :--- | :--- |
| `face_detection_yunet_2023mar.onnx` | `opencv-python-headless 4.11` (`cv2.FaceDetectorYN`, CPU) | Solo-face enforcement (blocks `0` or `>=2` faces incl. `>=4.5%` background faces), 5-point landmarks, `>=14%` face size, `<=28°` eye-roll tilt, yaw centering, and edge-clip guard. |
| `fairface_age_gender_fp16.onnx` | `cv2.dnn` (`224×224` Umeyama SVD 5-pt ArcFace align + flip TTA) | 100% local gender/photo-fit eligibility with 2-tier hard-block vs soft `PHOTO_*_REVIEW` flags & desk override; race logits discarded. |
| `ai_vs_human_siglip_q8.onnx` | `onnxruntime 1.32` (`CPUExecutionProvider`, INT8 quantized) | Blocks AI-generated/synthetic avatars (`P(ai) >= 0.85` hard reject, `>= 0.60` review flag) paired with C2PA/Midjourney/DALL-E/Photoshop EXIF/XMP/PNG chunk inspection + `SHA-256` & dual 64-bit `dHash` dedupe. |

### Payments & Infrastructure
| Layer | Stack & Integration | Production Configuration |
| :--- | :--- | :--- |
| **Payment Gateways** | **Easebuzz Hosted Redirect + Checkout v2** (primary) + `MockGatewayAdapter` + `PaymentGatewayAdapter` ABC | Runtime Mock/Beta/Prod switcher (`0019`), isolated Beta/Prod keys, `initiateLink` + Option 4-B `split_payments`, SHA-512 hashes (incl. `additional_charges="0.00"` quirk), `show_payment_mode` lock, unified `pt_sync.py`, dedicated `surl`/`furl` `303` callbacks, S2S `v2.1/retrieve`, `GET /payments/status/{txnid}`, and idempotent webhooks. |
| **Nginx & Docker Stack** | `Docker Compose` (`postgres:16-alpine`, `backend:8000`, `nginx:8080`) | `/api/` proxy preserving upstream `$forwarded_proto` for TLS terminators, `client_max_body_size 12m`, strict CSP (`script-src 'self' https://ebz-static.s3.ap-south-1.amazonaws.com; frame-src 'self' https://pay.easebuzz.in https://testpay.easebuzz.in`), and `Permissions-Policy: camera=(self)`. |
| **Verification Suites** | `pytest 8.3`, `pytest-asyncio 0.25`, `httpx`, `@playwright/test 1.50` | `17` backend Pytest suites (incl. 864-line `test_payment_engine.py`, `test_schedule_window.py`, webhook+verify concurrency, splits/GST, FairFace/SigLIP, family phone locks, security) + `5` Playwright browser specs. |

---

## 2. Drop-In Copy-Paste Starter Template Packs

Load these self-contained production starter packs when scaffolding a new portal in an empty directory:
- **[Template Pack 1 — Backend Auth, CSRF, Startup Guards, Bank Vault, PII Logger & Counters](./templates/backend-auth-security-and-vault-pack.md)**
- **[Template Pack 2 — Convenience-Fee/18%-GST Engine, Option 4-B Splits, Runtime Switcher, `pt_sync`, `txnid` & Easebuzz Gateway](./templates/easebuzz-split-and-fee-engine-pack.md)**
- **[Template Pack 3 — Offline 3-Model ONNX Photo KYC, Dual 64-Bit `dHash` & React Photo Uploader](./templates/onnx-photo-kyc-and-dhash-pack.md)**
- **[Template Pack 4 — OnFees 2027 CSS Tokens, `RegistrationFormShell`, `PaymentModeSelector` & Dynamic Form Shells](./templates/dynamic-forms-and-onfees2027-ui-pack.md)**
- **[Template Pack 5 — Bundled `DejaVuSans` `₹` Entry-Fee-Only A4 Receipt PDF, QR Poster (`localhost` Guard), Safe CSV & Photo-Embedded `.xlsx`](./templates/pdf-receipts-qr-posters-and-exports-pack.md)**
- **[Template Pack 6 — Docker Compose, Non-Root Dockerfiles, Nginx `$forwarded_proto` + Easebuzz CSP & Pytest Harness](./templates/devops-docker-nginx-and-testing-pack.md)**
- **[Dedicated Payments Master Packs (Full Gateway + Status UI + Admin Ops + ERP Ledger)](../payments/BLUEPRINT.md)**

---

## 3. Complete 28-Subsystem Catalog (Everything Built in Kalpataru)

| # | Subsystem Built in Kalpataru | Reusable Purpose in Any Application | Reference |
| :--- | :--- | :--- | :--- |
| **1** | **Integer-Paise Monetary Model & Exact Decimal Math** | Zero-float-drift pricing, GST, convenience charges & bank settlements | [Ref 01](./references/01-architecture-auth-security-and-vault.md) |
| **2** | **Fail-Fast Environment & `staging`/`production` Guards** | Prevent live launches with `mock`/`test` gateways, weak secrets or HTTP cookies | [Ref 01](./references/01-architecture-auth-security-and-vault.md) |
| **3** | **Argon2id + `HttpOnly` JWT + Double-Submit CSRF + `Sec-Fetch-Site`** | Stateless browser-safe Admin session auth immune to CSRF & timing enumeration | [Ref 01](./references/01-architecture-auth-security-and-vault.md) |
| **4** | **Multi-Worker PG Lockout, SlowAPI & Chunked Body Limiter** | Brute-force protection without email-DoS, mobile order throttles & 413 stream guard | [Ref 01](./references/01-architecture-auth-security-and-vault.md) |
| **5** | **Hybrid Finance Ledger & AES-256-GCM Treasury Bank Vault** | Masked treasury settings, HKDF+AESGCM bank/UPI encryption & 30s step-up password reveal | [Ref 01](./references/01-architecture-auth-security-and-vault.md) |
| **6** | **UUIDv4 + Signed Receipt Token Gate & PII-Redacting Logger** | Anti-IDOR public status pages, 15m HMAC PDF tokens, last-4 unlock & zero-PII logs | [Ref 01](./references/01-architecture-auth-security-and-vault.md) |
| **7** | **Configurable Convenience-Fee + `18%` GST Engine** | `FLAT`/`PERCENTAGE`/`SLAB` rules (`UPI ₹5`, `NB ₹15`, `DC/CC 1.5%` + `18%` GST), `PAYER` vs `MERCHANT` bearer & `409` drift headers | [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) |
| **8** | **Option 4-B Multi-Organizer + Fixed Platform Split Engine** | Route base fees per event to organizer sub-merchants + convenience+GST to fixed platform | [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) |
| **9** | **Runtime Mock / Beta / Production Switcher & Key Isolation (`0019`)** | Live Admin toggle (`Mock` / `Beta` / `Prod`), isolated `EASEBUZZ_BETA_*` & `EASEBUZZ_PROD_*` keys, hard `APP_ENV=production` lock | [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) |
| **10** | **Unified PT + Sub-Order + Attempt Sync (`pt_sync.py`)** | Mirror single-category & dynamic-form orders into `PaymentTransaction` + `PaymentTransactionItem` + `PaymentGatewayAttempt` | [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) |
| **11** | **CSPRNG `txnid` Generator & Pipe-Safe SHA-512 Signing** | Collision-proof `<=40`-char retry-safe `txnid`s + Easebuzz `additional_charges="0.00"` reverse-hash guard | [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) |
| **12** | **`show_payment_mode` Gateway Lock & Arbitrage Detector** | Lock checkout to chosen instrument (`UPI\|DC\|CC\|NB\|MW`); flag mismatches for reconciliation | [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) |
| **13** | **Dedicated `surl`/`furl` Callbacks, Status API & `PaymentStatusPage`** | Never trust route hint; live S2S `v2.1/retrieve`, `GET /payments/status/{txnid}?refresh=true`, hosted redirect allowlist & 6-state recovery UX | [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) |
| **14** | **Attempt Ledger, Superseded Capture & Double-Pay Guard** | Confirm delayed retry captures without orphaning money; stamp true double-pays `DUPLICATE_PAID_NEEDS_REFUND` | [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) |
| **15** | **`SELECT ... FOR UPDATE` Gapless `1201+` Receipts & `/recover`** | Race-proof sequential receipt numbering, entry-fee-only PDF receipts (`eef1994`), and self-service receipt recovery | [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) |
| **16** | **YuNet Solo-Face, Landmarks, Pose & Background-Face Guard** | Reject group photos, cropped chins/foreheads, >28° head tilt, side profiles & tiny faces | [Ref 03](./references/03-offline-onnx-photo-kyc-dhash-and-child-id.md) |
| **17** | **FairFace FP16 Photo Eligibility & Desk Override** | Block wrong-gender portraits (and cross-category `photo_id` swaps) with Admin desk override | [Ref 03](./references/03-offline-onnx-photo-kyc-dhash-and-child-id.md) |
| **18** | **SigLIP Q8 AI-Portrait, C2PA Metadata & Skin/Text Blocker** | Block Midjourney/DALL-E/ChatGPT avatars, masks/sunglasses, meme text & blurry frames | [Ref 03](./references/03-offline-onnx-photo-kyc-dhash-and-child-id.md) |
| **19** | **3-Layer `SHA-256` + Full & Face 64-Bit `dHash` Dedupe** | Catch WhatsApp re-compressed or re-cropped duplicate portraits while allowing draft retries | [Ref 03](./references/03-offline-onnx-photo-kyc-dhash-and-child-id.md) |
| **20** | **EXIF-Preserving Client Compression & Encrypted Child ID Vault** | Auto-shrink `>3.5 MB` mobile photos; store minor age-proof PDFs/JPGs in AES-256-GCM | [Ref 03](./references/03-offline-onnx-photo-kyc-dhash-and-child-id.md) |
| **21** | **IST Scheduled Divisions, Confirmed Caps & Offline Walk-In Desk** | `opens_at`/`closes_at` IST windows, confirmed-only seat caps, and Cash/NEFT/UPI/Cheque desk entry + batch settlement | [Ref 04](./references/04-dynamic-forms-categories-family-phone-and-sequences.md) |
| **22** | **Split-Studio Dynamic Form Builder & 6 Seeded Templates** | Section/field toggles, `<=25` custom fields, `₹0` instant confirmation, clone & safe delete | [Ref 04](./references/04-dynamic-forms-categories-family-phone-and-sequences.md) |
| **23** | **Family-Safe Mobile Uniqueness & Live `/phone/check`** | Lock 1 mobile per adult division while allowing siblings on 1 parent phone + alt-SIM duplicate block | [Ref 04](./references/04-dynamic-forms-categories-family-phone-and-sequences.md) |
| **24** | **Per-Category & Per-Form Gapless Sequence Numbers (`#1..N`)** | Auction/roster serial numbers assigned only upon `PAID` confirmation via locked counters | [Ref 04](./references/04-dynamic-forms-categories-family-phone-and-sequences.md) |
| **25** | **OnFees 2027 Design System & Single-Page `RegistrationFormShell`** | Cobalt/Green tokens, live capacity cards, sticky summary rail, `PaymentModeSelector` & `MockCheckoutPanel` | [Ref 05](./references/05-onfees-2027-ui-pdfs-qr-posters-and-exports.md) |
| **26** | **`max-w-[1360px]` Admin Console, Payment Engine & `<dialog>` Dossier** | 4-card KPI strip, debounced filters, PT reconciliation desk, bank vault & top-layer slide-over inspector | [Ref 05](./references/05-onfees-2027-ui-pdfs-qr-posters-and-exports.md) |
| **27** | **1-Page A4 `DejaVuSans` `₹` Receipts, QR Posters & OOXML `.xlsx`** | Entry-fee-only physical-book receipt PDF, `localhost`-guarded A4 QR posters, safe CSV & photo-embedded Excel | [Ref 05](./references/05-onfees-2027-ui-pdfs-qr-posters-and-exports.md) |
| **28** | **Complete 21-Table Schema (`0001..0020`) & 10 Prod Postmortems** | Full table/index/endpoint map + battle-tested fixes for gateway, split, callback, photo & family edge cases | [Ref 06](./references/06-complete-schema-and-issues-fixes-postmortem.md) |

---

## 4. Cross-Domain Translation Matrix (Reuse for Any Public Fee Portal)

Before writing code for a new public fee-collection domain, map Kalpataru's battle-tested primitives using this matrix:

| Kalpataru Primitive | Sports League / Tournament | College Fest / Cultural Event | Marathon / Ticketed Conference | Society / Club Membership | Exam / Camp Fee Portal |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `Category` (`men`, `boys`…) | Auction Divisions | Flagship Competition Tracks | Race Distances (`5K`/`10K`/`21K`) / Pass Tiers | Resident / Family Membership Tiers | Grade / Subject / Batch Streams |
| `PublishedForm` (`dynamic_forms`) | Side Tournaments (Kabaddi, Football) | Workshops, Hackathons, Pronites | Side-Events, Gala Dinners, Expo Booths | Cultural Nights, Festival Contributions | Short Courses, Skill Bootcamps |
| `wing` + `canonical_flat_key` | Tower / Wing + Flat No. | College Code + Roll / Team ID | Corp / Club Name + Bib Group | Building / Villa / Plot Number | School / Center Code + Roll No. |
| `PlayerPhoto` (3-ONNX + `dHash`) | Auction Dossier & Jersey ID Photo | Fest Security Badge Portrait | Bib-Pickup Facial Verification | Smart-Card Member Portrait | Hall-Ticket / Admit-Card Biometric Photo |
| `RegistrationIdCard` (AES-GCM) | Minor School / Birth Age-Proof | College ID / Bonafide Card | Senior / Student Discount Proof | Ownership / Tenancy Agreement | Aadhaar / Marksheet / Category Cert |
| `SettlementAccount` (`4-B` Split) | Society Corpus vs Sports Sub-Account | Dept / Club Accounts + Platform Fee | Charity Partner + Organizer + Platform | Maintenance vs Sinking Fund + Platform | Exam Board + Coaching Center + Platform |
| `DIRECT_BANK` / `CASH` Walk-In | Society Office Desk Entry | Campus Registration Desk Cash/UPI | Expo On-Spot Bib Counter | Club Reception Cheque / NEFT | Center Offline Challan Desk |
| `sequence_no` + `receipt_no` | Auction Player `#N` + Receipt `#1201` | Performance Slot `#N` + Pass `#1201` | Bib Seed `#N` + Tax Receipt `#1201` | Member Roster `#N` + Voucher `#1201` | Seat / Roll `#N` + Fee Receipt `#1201` |
| `PaymentStatusPage` + `/recover` | Pending UPI Re-Check & Receipt Lookup | Fest Pass / QR Ticket Re-Download | Bib Confirmation Slip Lookup | Annual Receipt Re-Download | Hall-Ticket / Fee Receipt Recovery |

---

## 5. 6-Phase Rapid Execution Sequence

1. **Scaffold Core, Auth, Vault & Counters:** Drop in [Template Pack 1](./templates/backend-auth-security-and-vault-pack.md) (`config.py` fail-fast guards + Beta/Prod key isolation, Argon2id + `HttpOnly` JWT + `X-CSRF-Token`, `StreamingBodyLimitMiddleware`, `vault.py` AES-256-GCM, PII log filter, and `counters` `SELECT ... FOR UPDATE` allocator).
2. **Wire Unified Payment Engine, Runtime Switcher, `pt_sync` & Dedicated Callbacks:** Drop in [Template Pack 2](./templates/easebuzz-split-and-fee-engine-pack.md) + [Ref 02](./references/02-unified-payment-engine-easebuzz-splits-and-gst.md) (or load [../payments/BLUEPRINT.md](../payments/BLUEPRINT.md) for the complete frontend+backend payment kit): `fee_engine.py`, Option 4-B `split_engine.py`, `txnid.py`, `pt_sync.py`, `ResolvedPaymentRuntime` (`0019`), `EasebuzzGatewayAdapter` (`additional_charges="0.00"` fallback + `show_payment_mode`), dedicated `surl`/`furl` `303` callbacks, `GET /payments/status/{txnid}?refresh=true`, and idempotent `/webhooks/easebuzz`.
3. **Enable Offline ONNX Photo KYC & Encrypted ID Vault:** Drop in [Template Pack 3](./templates/onnx-photo-kyc-and-dhash-pack.md) + [Ref 03](./references/03-offline-onnx-photo-kyc-dhash-and-child-id.md) (`YuNet` + `FairFace` + `SigLIP` CPU checks, `SHA-256` + dual 64-bit `dHash` dedupe, `imageCompress.ts`, and AES-GCM `registration_id_cards`).
4. **Configure Divisions, Dynamic Form Studio & Family Phone Rules:** Apply [Ref 04](./references/04-dynamic-forms-categories-family-phone-and-sequences.md) (`categories`, `form_templates` + `published_forms` + `form_registrations`, `0014` family-safe uniqueness indexes, live `/api/v1/phone/check`, and offline Walk-In Desk).
5. **Apply OnFees 2027 UI, `PaymentStatusPage`, Entry-Fee-Only PDFs & Exports:** Drop in [Template Pack 4](./templates/dynamic-forms-and-onfees2027-ui-pack.md) and [Template Pack 5](./templates/pdf-receipts-qr-posters-and-exports-pack.md) (`index.css`, `RegistrationFormShell`, `PaymentModeSelector`, `PaymentStatusPage`, `AdminModalDialog`, `DejaVuSans` `₹` Entry-Fee-Only 1-page A4 Receipt PDF, `localhost`-checked QR Poster PDF, formula-safe CSV, and photo-embedded `.xlsx`).
6. **Run Concurrency, Security & Money-Path Verification:** Assert concurrent `/verify` + `/webhooks/easebuzz` yields one `receipt_no`, test Beta/Prod key isolation & `APP_ENV=production` mock lock, verify `additional_charges="0.00"` reverse hash & `show_payment_mode` mismatch flagging, confirm `surl`/`furl` + `PaymentStatusPage` states, and run Playwright smoke flows ([Ref 06](./references/06-complete-schema-and-issues-fixes-postmortem.md)).

---

## 6. Hard Non-Negotiable Invariants

1. **Integer Paise & Exact `Decimal` Only:** Store every fee, convenience charge, GST amount, and net settlement in integer paise (`100` paise = `₹1`). Ban `float` in `fee_engine.py` and `split_engine.py`; enforce `sum(split_legs) == total_payable` to the exact paisa, set `gateway_fee_paise = 0` when `fee_bearer == 'PAYER'`, omit `₹0` platform legs, and print **only** `fee_paise` on official organizational PDF receipts (`eef1994`).
2. **`SELECT ... FOR UPDATE` Gapless Counters & Monotonic `PAID` State:** Allocate `receipt_no` (`1201+`) and `sequence_no` (`1..N`) strictly inside a row-locked DB transaction upon `PAID` transition. Late `failure` webhooks or superseded retry callbacks must **never** downgrade an already-`PAID` registration/PT; true double-captures must stamp `DUPLICATE_PAID_NEEDS_REFUND`.
3. **Key Isolation, `APP_ENV=production` Lock & `show_payment_mode` Audit:** Keep Beta and Production Easebuzz keys/salts strictly isolated; hard-block Mock/Beta toggles when `APP_ENV=production`; lock Easebuzz checkout via `show_payment_mode` and verify both `additional_charges` and empty-charge SHA-512 reverse hashes (`hmac.compare_digest`).
4. **Never Trust `surl` Route Alone:** Route both `/callback/easebuzz/success` and `/failure` through one cryptographic + S2S `v2.1/retrieve` verifier, returning `303 See Other` to `/register/success/{uuid}?token=...` or `/register/payment-status?status=...` and allowlisting hosted checkout hosts (`pay.easebuzz.in/pay/`, `testpay.easebuzz.in/pay/`).
5. **Family-Safe Mobile Uniqueness:** Enforce 1 mobile per adult division, but key kid/family divisions by `(category_id, mobile, normalized_name_key)` + `(category_id, canonical_flat_key, normalized_name_key)` + cross-parent SIM check so parents can register siblings while blocking duplicate entries of the same child.
6. **UUIDv4 Anti-IDOR, `HttpOnly`+CSRF & Zero PII in Logs/Public APIs:** Keep admin JWTs in `HttpOnly` `SameSite=Strict` cookies + `X-CSRF-Token`, expose only `uuid` publicly, gate PDFs behind 15m HMAC tokens or last-4 unlock, encrypt bank accounts & child ID cards with `AES-256-GCM` (30s auto-hide on admin reveal), and scrub PII via `PiiRedactingFilter`.
