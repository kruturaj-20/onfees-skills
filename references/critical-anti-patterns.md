# Critical Anti-Patterns — Side-by-Side `Incorrect` vs `Correct` (`onfees`)

> **Format:** Modeled on `vercel-labs/agent-skills` & `supabase/agent-skills` (`Impact: CRITICAL | HIGH`), pairing exact failure code against production-verified OnFees implementations. Back to [../SKILL.md](../SKILL.md).

---

## 1. `[CRITICAL]` Money Math, `18%` GST & Gateway `split_payments` (`money-exact-decimal`)

Floating-point math drifts `±1` paisa (`1000 * 0.0115 * 1.18 = 13.569999999999999`), and Easebuzz rejects `split_payments` payloads containing `0.0` legs or sums differing by `₹0.01` from `amount`.

**Incorrect (float drift + `0.0` split leg crashes Zero-UPI checkout):**
```python
fee = round(base_rupees * 0.015, 2)
gst = round(fee * 0.18, 2)
total = base_rupees + fee + gst
splits = {"kalpataru_organizer": base_rupees, "onfees_convenience": fee + gst}  # Sends 0.0 on Zero-UPI!
```

**Correct (integer paise + `Decimal` `ROUND_HALF_UP` + `₹0` leg omitted):**
```python
from decimal import Decimal, ROUND_HALF_UP

Q2 = Decimal("0.01")
base = (Decimal(base_paise) / Decimal(100)).quantize(Q2)
fee = (base * Decimal("1.50") / Decimal(100)).quantize(Q2, rounding=ROUND_HALF_UP)
gst = (fee * Decimal("18.00") / Decimal(100)).quantize(Q2, rounding=ROUND_HALF_UP)
conv_total = fee + gst
total = base + conv_total

splits: dict[str, float] = {"kalpataru_organizer": float(base)}
if conv_total > Decimal("0.00"):
    splits["onfees_convenience"] = float(conv_total)  # Omitted when ₹0!
```

---

## 2. `[CRITICAL]` PostgreSQL `FORCE RLS`, Pooled GUCs, Views & FK Indexes (`security-rls-complete`)

Three silent multi-tenant leaks in PostgreSQL (`onfees/phd` + `supabase-postgres-best-practices`):
1. `ENABLE ROW LEVEL SECURITY` alone exempts the table-owner DB role unless `FORCE ROW LEVEL SECURITY` is also set.
2. `set_config(..., false)` leaks `app.current_institute_id` across pooled `asyncpg` connections.
3. SQL `VIEW`s execute as view owner (bypassing RLS!) unless `WITH (security_invoker = true)` is set, and unindexed `institute_id` columns cause full-table sequential scans on every RLS query.

**Incorrect (owner bypasses RLS, pooled session leaks tenant, view bypasses RLS, unindexed FK):**
```sql
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
SELECT set_config('app.current_institute_id', '...', false); -- Session-scoped: bleeds into next HTTP request!
CREATE VIEW v_student_dues AS SELECT * FROM students;        -- Runs as owner, bypasses RLS!
```

**Correct (`FORCE RLS` + transaction-local `true` + `security_invoker` + tenant index):**
```sql
CREATE INDEX IF NOT EXISTS ix_students_institute_id ON students (institute_id);
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
ALTER TABLE students FORCE ROW LEVEL SECURITY;

SELECT set_config('app.rls_enabled', 'on', true);            -- Transaction-local ('true'): resets on commit/rollback!
SELECT set_config('app.current_institute_id', :inst_id, true);

CREATE VIEW v_student_dues WITH (security_invoker = true) AS
SELECT * FROM students WHERE is_deleted = FALSE;
```

---

## 3. `[CRITICAL]` Webhook vs Browser `/verify` Race & Deadlock-Free Locks (`lock-idempotent-capture`)

Browser callbacks and S2S webhooks arrive within milliseconds of each other. Checking `payment_status` before row-locking allocates two `receipt_no`s, while unsorted advisory locks deadlock under concurrent retries.

**Incorrect (TOCTOU double-receipt race + unsorted lock order + non-constant-time hash check):**
```python
if payload["hash"] != expected_hash:  # Timing side-channel!
    raise HTTPException(400)
reg = await db.get(Registration, reg_id)
if reg.payment_status != "PAID":      # Both /verify and webhook enter simultaneously!
    reg.receipt_no = await next_receipt(db)
    reg.payment_status = "PAID"
```

**Correct (`hmac.compare_digest` + sorted `pg_advisory_xact_lock` + `SELECT ... FOR UPDATE`):**
```python
import hmac
from sqlalchemy import select, text

if not hmac.compare_digest(payload["hash"].lower(), expected_hash.lower()):
    raise HTTPException(400, "Invalid signature")

for key in sorted({f"mob:{mobile}:{cat_id}", f"flat:{flat_key}:{name_key}:{cat_id}"}):
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": key})

reg = (await db.execute(select(Registration).where(Registration.id == reg_id).with_for_update())).scalar_one()
if reg.payment_status == "PAID":
    return reg  # Idempotent replay (or flag DUPLICATE_PAID_NEEDS_REFUND if distinct easepayid)
reg.receipt_no = await allocate_next_counter(db, "receipt_no", initial_last_value=1200)
reg.payment_status = "PAID"
```

---

## 4. `[HIGH]` Async SQLAlchemy `MissingGreenlet` Relationship Crashes (`data-async-eager-safe`)

Accessing an unloaded ORM relationship inside a serializer, PDF builder, or Excel exporter raises `sqlalchemy.exc.MissingGreenlet` at runtime in `AsyncSession`.

**Incorrect (triggers implicit sync IO inside async serializer/exporter):**
```python
regs = (await db.execute(select(Registration))).scalars().all()
for r in regs:
    cat_name = r.category.name               # CRASH: MissingGreenlet!
    photo_bytes = r.photo.image_data if r.photo else None
```

**Correct (`selectinload` in query + `sa_inspect(r).unloaded` guard in serializer):**
```python
from sqlalchemy import inspect as sa_inspect, select
from sqlalchemy.orm import selectinload

regs = (
    await db.execute(
        select(Registration).options(selectinload(Registration.category), selectinload(Registration.photo))
    )
).scalars().all()

photo_bytes = r.photo.image_data if ("photo" not in sa_inspect(r).unloaded and r.photo) else None
```

---

## 5. `[CRITICAL]` CSS Sticky Headers, `:user-invalid`, Tailwind v4 & React 19 DOM (`ui-modern-floor`)

Four high-frequency frontend bugs across React 19 & Tailwind CSS v4:
1. `overflow-x: hidden` on `html`/`body` creates a scroll container that **breaks `position: sticky`** topbars, summary rails, and table headers (`overflow-x: clip` fixes overflow *without* breaking `sticky`!).
2. Bare `:invalid` turns every empty `required` input red on initial page load.
3. Wrapping text nodes in `<span>` for i18n crashes React 19 reconciliation with `NotFoundError: Failed to execute 'removeChild' on 'Node'`.
4. Missing `min-h-0` on flex children traps inner scroll panes and clips bottom buttons.

**Incorrect (breaks `sticky`, red-on-mount forms, clipped flex scroll):**
```css
html, body { overflow-x: hidden; }            /* Breaks position: sticky rails & headers! */
.input:invalid { border-color: #dc2626; }     /* Red error borders before user types a character! */
.studio-pane { flex: 1; overflow-y: auto; }   /* Grows past viewport instead of scrolling! */
```

**Correct (`overflow-x: clip` + `:user-invalid` + `flex-1 min-h-0`):**
```css
html, body { overflow-x: clip; }
.input:user-invalid { border-color: #dc2626; }
.studio-pane { flex: 1 1 0%; min-height: 0; overflow-y: auto; }
```

---

## 6. `[HIGH]` Indian `+91` Mobile Paste & ReportLab `₹` Font Rendering (`io-india-localization`)

**Incorrect (`maxLength={10}` chops `+919876543210` to `9198765432`; `Helvetica` prints black `■` for `₹`):**
```tsx
<input maxLength={10} onChange={(e) => setPhone(e.target.value.replace(/\D/g, ''))} />
```
```python
c.setFont("Helvetica-Bold", 12)
c.drawString(40, 700, "Paid: ₹ 1,000/-")  # Renders black tofu box instead of ₹!
```

**Correct (`onPaste` pre-strip before 10-digit clamp; bundled `DejaVuSans` / `NotoSans` TTF):**
```tsx
<input
  maxLength={10}
  value={digits10}
  onPaste={(e) => {
    e.preventDefault();
    setDigits10(sanitizeIndianMobile10(e.clipboardData.getData('text'))); // Strips +91 / 0 first!
  }}
  onChange={(e) => setDigits10(sanitizeIndianMobile10(e.target.value))}
/>
```
```python
ensure_pdf_fonts_registered(FONTS_DIR)
c.setFont("DejaVuSans-Bold", 12)
c.drawString(40, 700, "Paid: ₹ 1,000/-")  # Crisp U+20B9 glyph on every OS/Docker container!
```

---

## 7. `[CRITICAL]` Gateway Key Bleed, `additional_charges="0.00"` Reverse Hash & Trusting SURL Routes (`payment-gateway-isolation-and-surl-verify`)

Four live payment-gateway security & reliability bugs caught in production Easebuzz deployments:
1. Sharing one `EASEBUZZ_KEY`/`SALT` across Beta and Production lets sandbox credentials bleed into production or fail hash checks.
2. Easebuzz sends `additional_charges="0.00"` in POST callbacks while signing the reverse SHA-512 hash **without** prepending `"0.00|"`.
3. Confirming a payment simply because a browser hit `/callback/easebuzz/success` lets any attacker POST a fake form to mark an unpaid registration `PAID`.
4. Passing an unvalidated `checkoutUrl` into `window.location.assign()` creates an open-redirect phishing vector.

**Incorrect (single key bleed, misses `"0.00"` quirk, trusts SURL route, unvalidated redirect):**
```python
@router.post("/callback/easebuzz/success")
async def easebuzz_surl(request: Request, db: AsyncSession = Depends(get_db)):
    form = await request.form()
    # BUG 1: Trusts SURL route without verifying reverse hash or calling S2S v2.1/retrieve!
    # BUG 2: Uses single global key/salt even when admin switched between Beta and Prod!
    await mark_paid(db, form["txnid"])
    return RedirectResponse("/register/success", status_code=303)
```
```typescript
window.location.assign(order.checkout_url); // BUG 3: No Easebuzz origin allowlist!
```

**Correct (isolated Beta/Prod keys, `"0.00"` reverse-hash fallback + S2S Retrieve, allowlisted redirect):**
```python
# 1. Isolate Beta vs Prod credentials with env-gated fallback
key, salt = settings.get_easebuzz_credentials(runtime.payment_target_env)

# 2. Constant-time reverse hash with Easebuzz additional_charges="0.00" fallback
if not hmac.compare_digest(compute_easebuzz_reverse_hash(..., additional_charges=add), received):
    if add not in {"0", "0.0", "0.00"} or not hmac.compare_digest(
        compute_easebuzz_reverse_hash(..., additional_charges=""), received
    ):
        raise HTTPException(400, "Invalid Easebuzz response hash signature.")

# 3. Same handler for SURL & FURL + live S2S v2.1/retrieve confirmation before marking PAID
```
```typescript
const ALLOWED = ['https://pay.easebuzz.in/pay/', 'https://testpay.easebuzz.in/pay/'] as const;
if (!ALLOWED.some((prefix) => candidate.startsWith(prefix))) {
  throw new Error('Blocked untrusted Easebuzz checkout URL.');
}
window.location.assign(candidate);
```
