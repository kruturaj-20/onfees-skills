# Reference 06 — 19-Module Flutter App, Dev Proxy & Hot-Reload Docker, Dual Playwright E2E & 62-Suite Pytest Harness

> **Starter Code:** Copy Dockerfiles, Nginx configs, `conftest.py`, and Playwright `TestAssets` / `attachErrorCollectors` from [Template Pack D — DevOps](./../templates/devops-docker-nginx-pack.md), [Template Pack A — Backend Core](./../templates/backend-core-pack.md), and [Template Pack G — E2E Generators](./../templates/biometrics-question-parser-and-e2e-pack.md).

---

## 1. Companion Flutter Mobile Architecture (`mobile/lib/` — 58 Dart Files, 19 Feature Modules)

1. **Smart Environment & Port Detection (`AppConfig._determineApiUrl`):**
   - Checks `--dart-define=API_BASE_URL` first → on Flutter Web (`kIsWeb`), uses same-origin `'${Uri.base.origin}/api/'` on proxy ports (`8000, 3300, 8003, 8004`) or deployed domains, and `'http://$host:8000/api/'` on random `flutter run -d chrome` dev ports → uses remote HTTPS URL on native Android/iOS.
2. **Dio Client, Redacting Security Logger & Offline Session Resilience (`api_client.dart`, `auth_provider.dart`):**
   - `FlutterSecureStorage` (`encryptedSharedPreferences: true`, `KeychainAccessibility.first_unlock`); `_SecurityLoggingInterceptor` suppresses bodies in `prod` and redacts `password -> '[REDACTED]'` on `auth/login` in `beta`; `extractErrorMessage` parses both string and Pydantic 422 list `detail`s.
   - **Role Gate & Staff Readiness:** Mobile login gates to `CANDIDATE` and `GUIDE` by default (`'Admin access is available on the web portal'`), while full `STAFF` Fee Desk & Approvals screens remain built-in behind `DEFAULT_ROLE_SCREENS["STAFF"]`.
   - **Offline Boot Preservation:** If `GET auth/me` fails with a timeout/network error (anything other than `401`), `AuthNotifier` keeps the user authenticated from cached `FlutterSecureStorage` state with an offline banner instead of logging them out!
3. **GoRouter Splash Deep-Link Bridge, Devanagari Anti-Tofu & Live Resume Sync:**
   - Encodes incoming deep links through `/splash?target=...` (`2350ms` tap-to-skip animation) and exempts `/login`, `/register`, and `/verify-letter*`.
   - `AppTheme.devanagariStyle` chains `['Noto Sans Devanagari', 'Nirmala UI', 'Mangal', 'Segoe UI', 'Arial Unicode MS', 'sans-serif']` to eliminate `□□□` tofu boxes.
   - `DynamicShellScreen` observes `AppLifecycleState.resumed` to refresh `MobileScreenConfig` live (`home` protected via `is_locked=True`), paired with `RoleSidebarDrawer` (`StudentStageContext` cumulative unlock mirror) and `/api/mobile/home-summary` (cap/vacancy KPIs, 6-stage stepper, contextual alerts, and live circulars).
4. **19 Native Feature Modules:** Full parity across Dynamic 8-Step Form Wizard (`package:pdf` dossier builder), PET Hall Ticket/Scorecard (`Printing.layoutPdf`) + CBT Terminal (`AppLifecycleState.inactive/paused` anti-cheat), Admissions/Merit/PRN, Coursework + Same-Day Attendance + SWAYAM + 90m CBT, RRC Shodhganga check, 6-Month RAC chapter sliders, Publications & Viva, Pre-Viva & Final Thesis (4-PDF + 6-digit Email OTP), Scholar Fees + Staff Counter Desk + Maker-Checker Approvals, Guide 6-Tab Supervision Workbench (`3+3` Referee Panel) + 5-Tab 360° Scholar Tracker, and QR Letter Verifier.

---

## 2. Dev Hot-Reload, `dev_proxy.py`, Dual-Vhost Nginx & Helper Scripts

- **4-Service Hot-Reload Stack (`docker-compose.dev.yml`):** `db` (`postgres:17-alpine` + `pg_isready` healthcheck), `backend` (`python:3.14-slim` `--reload`), `frontend` (anonymous `/app/node_modules` volume + `vite.config.ts` `usePolling: true` ignoring `playwright-report`/`test-results`), and `mobile` (`mobile/nginx.conf` `no-store` anti-cache for `flutter_service_worker.js`).
- **`dev_proxy.py` (`localhost:3300`):** Zero-dependency `ThreadingTCPServer` forwarding `/api/*` to staging HTTPS and `/` to local Flutter Web (`3305`)—handling `OPTIONS` preflight, stripping duplicate CORS/hop headers, setting Chrome `User-Agent`, and gunzipping **both `2xx` and `HTTPError` (`4xx`/`5xx`)** JSON payloads.
- **Production/Beta Nginx (`nginx_phd_hosts.conf`):** Loopback-bound containers (`127.0.0.1:8003/8004/5433`) fronted by dual vhosts (SPA domain + typo alias `pdhbeta` + API subdomain `phdapibeta`, `client_max_body_size 50M`), automated via `setup_nginx_beta.sh` (`certbot --nginx`) and `deploy_beta.sh`.

---

## 3. Dual Playwright E2E Architecture & 62-Suite Pytest Harness

### Playwright E2E (`playwright.config.ts` & `frontend/e2e/`)
- **Dual Configs:** Root staging config (`workers: 1`, `permissions: ['camera']` for headless MediaPipe webcam tests) + `frontend/playwright.config.ts` (`test:e2e:fees:smoke`, `test:e2e:fees:money`).
- **Key E2E Patterns:**
  1. **Container-Exec Money Seeder:** `execSync('docker exec ... python scripts/e2e_seed_charged_candidate.py')` parses the last stdout JSON line to run real online-pay + counter-cash + waiver + reconciliation loops (`fees-money-path.spec.ts`).
  2. **In-Memory Binary & Malware Buffers (`TestAssets`):** Generates valid `%PDF-1.4`/`%%EOF` and `JFIF` buffers at exact MB sizes alongside `MZ\x90\x00` disguised `.pdf` executables.
  3. **Fast `localStorage` Session Injection & Zero-500 Collector:** `addInitScript` injects `onfees_token` / `onfees_cand_token` while `attachErrorCollectors` asserts `0` `pageerror`s and `0` HTTP `>=500` responses across every module.

### Pytest Backend Suite (`backend/tests/` — 62 Files)
- **Guardrails (`conftest.py`, `pytest.ini`):** Refuses non-`_test` DBs; sets env vars before `app.*` imports; session-scoped `anyio_backend = "asyncio"`; `_reset_login_rate_limiter` autouse fixture; `addopts = -p no:cacheprovider` (prevents Windows `.pytest_cache` locks); `tzdata>=2024.1` for Windows `ZoneInfo("Asia/Kolkata")`.
- **Dual Test Mode:** Live-DB integration helpers (`tests/helpers.py`: `pay()` 4-call HMAC flow) **plus** `<0.5s` DB-less `unittest.IsolatedAsyncioTestCase` suites (`AsyncMock(spec=AsyncSession)`).
- **Mandatory Release Gates:** Double `migrate_down()`/`migrate_up()` loop (`test_05`), `validate_api_registry_coverage(app) == []`, `asyncio.gather` race tests on payment verify & last guide slot, `HIGH_RISK_MODULES` non-inheritance check, cross-tenant `0`-row/`404` isolation, and `npm run check:i18n`.

---

## 4. Structured Multi-Section Git Commit Standard

```text
<type>(<scope>): <concise lowercase summary covering the key areas>

1. <Numbered Area Heading in Title Case>
- <Imperative verb> <exact routers, services, models, components, or pages> to <specific behavior>
- <Second concrete change and verification spec>
```
