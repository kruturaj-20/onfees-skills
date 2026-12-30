# Template Pack 4 — OnFees 2027 CSS Tokens, `RegistrationFormShell`, `PaymentModeSelector` & Dynamic Form Shells

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **References:** [Ref 04](../references/04-dynamic-forms-categories-family-phone-and-sequences.md) • [Ref 05](../references/05-onfees-2027-ui-pdfs-qr-posters-and-exports.md)

Drop-in Tailwind CSS v4 OnFees 2027 design tokens, zero-float convenience-fee preview math, `PaymentModeSelector`, single-page `RegistrationFormShell`, `RadioCardGroup`, native `<dialog>` `AdminModalDialog`, and universal config-driven `DynamicFormRenderer`.

---

## 1. `frontend/src/index.css` — OnFees 2027 Tokens, `@container` Tables & `<dialog>`

```css
@import "tailwindcss";

@theme {
  --font-sans: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace;

  --color-ivory: #f5f8fc;
  --color-ivory-muted: #eaf0f8;
  --color-surface: #ffffff;
  --color-ink: #0f213d;
  --color-ink-muted: #516583;
  --color-rule: #d6e0ee;
  --color-rule-strong: #b4c5dc;
  --color-emerald: #3c69b3;      /* OnFees Cobalt Blue */
  --color-emerald-dark: #2b5193;
  --color-stadium: #162f59;      /* Deep OnFees Navy */
  --color-gold: #37b558;         /* OnFees Leaf Green */
  --color-crimson: #c81e1e;
}

.tabular-mono { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }
.onfees-accent-bar { height: 4px; width: 100%; background: linear-gradient(90deg, #3c69b3 0%, #3c69b3 72%, #37b558 72%, #37b558 100%); }
.kpl-admin-sidebar { background: linear-gradient(180deg, #162f59 0%, #1e3e73 100%); }

.kpl-input {
  min-height: 46px; width: 100%; border-radius: 0.625rem; border: 1px solid var(--color-rule-strong);
  background: var(--color-surface); padding: 0.625rem 0.875rem; font-size: 0.9375rem; color: var(--color-ink);
}
.kpl-input:focus-visible { outline: 2px solid var(--color-emerald); outline-offset: 1px; border-color: var(--color-emerald); }

/* Container-query ledger table -> stacked mobile cards */
.kpl-table-container { container-type: inline-size; }
@container (width < 760px) {
  .kpl-responsive-table thead { display: none; }
  .kpl-responsive-table tbody, .kpl-responsive-table tr, .kpl-responsive-table td { display: block; width: 100%; }
  .kpl-responsive-table tr { margin-bottom: 0.75rem; border: 1px solid var(--color-rule); border-radius: 0.75rem; background: var(--color-surface); padding: 0.75rem; }
  .kpl-responsive-table td { display: flex; justify-content: space-between; gap: 0.75rem; padding: 0.375rem 0; }
  .kpl-responsive-table td[data-label]::before { content: attr(data-label); font-size: 0.7rem; font-weight: 700; text-transform: uppercase; color: var(--color-ink-muted); }
}

dialog.kpl-dialog::backdrop, dialog.kpl-drawer::backdrop { background: rgb(15 33 61 / 0.52); backdrop-filter: blur(2px); }
dialog.kpl-drawer { margin: 0 0 0 auto; height: 100dvh; max-height: 100dvh; width: min(100vw, 520px); }
```

---

## 2. `frontend/src/lib/feePreview.ts` — Zero-Float Paise Formatter & `18%` GST Preview

```typescript
export type SelectablePaymentMode = 'UPI' | 'DEBIT_CARD' | 'CREDIT_CARD' | 'NETBANKING';

export function formatRupeesFromPaise(paise: number): string {
  const rupees = Math.floor(paise / 100);
  const rem = Math.abs(paise % 100);
  const base = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(rupees);
  return rem === 0 ? `₹${base}` : `₹${base}.${String(rem).padStart(2, '0')}`;
}

/** Parse '5.00', '1.50', '18.00' into integer hundredths (paise or bps) with zero IEEE-754 float drift. */
export function parseDecimalHundredths(raw: string | number | null | undefined): number {
  const m = /^(\d+)(?:\.(\d+))?$/.exec(String(raw ?? '').trim());
  if (!m) return 0;
  const frac = (m[2] ?? '').padEnd(3, '0');
  return Number(m[1]) * 100 + Number(frac.slice(0, 2)) + (Number(frac[2]) >= 5 ? 1 : 0);
}

export function computeModeFeePreview(
  baseFeePaise: number,
  rule: { type: 'FLAT' | 'PERCENTAGE'; flat_amount?: string; percent?: string },
  gstPercent = '18.00',
  feeBearer: 'PAYER' | 'MERCHANT' = 'PAYER',
) {
  if (baseFeePaise <= 0 || feeBearer === 'MERCHANT') {
    return { platformFeePaise: 0, gstPaise: 0, conveniencePaise: 0, totalPayablePaise: baseFeePaise };
  }
  const gstBps = parseDecimalHundredths(gstPercent);
  const platformFeePaise =
    rule.type === 'FLAT'
      ? parseDecimalHundredths(rule.flat_amount)
      : Math.floor((baseFeePaise * parseDecimalHundredths(rule.percent) + 5000) / 10000);
  const gstPaise = Math.floor((platformFeePaise * gstBps + 5000) / 10000);
  const conveniencePaise = platformFeePaise + gstPaise;
  return { platformFeePaise, gstPaise, conveniencePaise, totalPayablePaise: baseFeePaise + conveniencePaise };
}
```

---

## 3. `PaymentModeSelector.tsx` — Live Convenience-Fee + `18%` GST Instrument Picker

```tsx
import { computeModeFeePreview, formatRupeesFromPaise, type SelectablePaymentMode } from '../lib/feePreview';

const MODES: Array<{
  mode: SelectablePaymentMode; title: string; subtitle: string;
  rule: { type: 'FLAT' | 'PERCENTAGE'; flat_amount?: string; percent?: string };
}> = [
  { mode: 'UPI', title: 'UPI Apps / QR', subtitle: 'GPay, PhonePe, Paytm, BHIM', rule: { type: 'FLAT', flat_amount: '5.00' } },
  { mode: 'DEBIT_CARD', title: 'Debit Card', subtitle: 'RuPay, Visa, Mastercard', rule: { type: 'PERCENTAGE', percent: '1.50' } },
  { mode: 'CREDIT_CARD', title: 'Credit Card', subtitle: 'Visa, Mastercard, Amex', rule: { type: 'PERCENTAGE', percent: '1.50' } },
  { mode: 'NETBANKING', title: 'NetBanking', subtitle: 'All major Indian banks', rule: { type: 'FLAT', flat_amount: '15.00' } },
];

export function PaymentModeSelector({
  baseFeePaise, value, onChange,
}: {
  baseFeePaise: number; value: SelectablePaymentMode; onChange: (next: SelectablePaymentMode) => void;
}) {
  const active = MODES.find((m) => m.mode === value) ?? MODES[0];
  const breakdown = computeModeFeePreview(baseFeePaise, active.rule);

  return (
    <div className="space-y-4">
      <div role="radiogroup" aria-label="Select payment method" className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        {MODES.map((m) => {
          const prev = computeModeFeePreview(baseFeePaise, m.rule);
          const selected = m.mode === value;
          return (
            <label
              key={m.mode}
              className={[
                'flex cursor-pointer items-start justify-between gap-3 rounded-xl border p-3.5 transition-colors',
                selected ? 'border-emerald bg-[#F2F7FE] ring-1 ring-emerald' : 'border-rule bg-surface hover:border-rule-strong',
              ].join(' ')}
            >
              <div className="flex items-start gap-2.5">
                <input type="radio" name="payment_mode" checked={selected} onChange={() => onChange(m.mode)} className="mt-1 h-4 w-4 accent-emerald" />
                <div>
                  <span className="block text-sm font-bold text-ink">{m.title}</span>
                  <span className="block text-xs text-ink-muted">{m.subtitle}</span>
                </div>
              </div>
              <span className="tabular-mono shrink-0 text-xs font-bold text-emerald">
                {prev.conveniencePaise === 0 ? 'FREE' : `+${formatRupeesFromPaise(prev.conveniencePaise)}`}
              </span>
            </label>
          );
        })}
      </div>
      <div className="rounded-xl border border-rule bg-ivory p-3.5 text-xs">
        <div className="flex justify-between text-ink-muted">
          <span>Entry Fee</span>
          <span className="tabular-mono font-semibold text-ink">{formatRupeesFromPaise(baseFeePaise)}</span>
        </div>
        <div className="mt-1 flex justify-between text-ink-muted">
          <span>Convenience Fee + 18% GST ({active.title})</span>
          <span className="tabular-mono font-semibold text-ink">
            {formatRupeesFromPaise(breakdown.platformFeePaise)} + {formatRupeesFromPaise(breakdown.gstPaise)}
          </span>
        </div>
        <div className="mt-2 flex justify-between border-t border-rule pt-2 text-sm font-extrabold text-ink">
          <span>Total Payable</span>
          <span className="tabular-mono text-emerald">{formatRupeesFromPaise(breakdown.totalPayablePaise)}</span>
        </div>
      </div>
    </div>
  );
}
```

---

## 4. `RegistrationFormShell.tsx`, `RadioCardGroup.tsx`, `AdminModalDialog.tsx` & `DynamicFormRenderer.tsx`

```tsx
import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { PaymentModeSelector } from './PaymentModeSelector';
import { formatRupeesFromPaise, type SelectablePaymentMode } from '../lib/feePreview';

export function RegistrationSectionCard({
  stepNumber, title, subtitle, children,
}: {
  stepNumber: string; title: string; subtitle?: string; children: ReactNode;
}) {
  return (
    <section className="overflow-hidden rounded-2xl border border-rule bg-surface shadow-xs">
      <div className="onfees-accent-bar" />
      <div className="border-b border-rule px-5 py-4 sm:px-6">
        <div className="flex items-center gap-2.5">
          <span className="tabular-mono inline-flex h-6 items-center rounded-md bg-[#EAF1FB] px-2 text-xs font-extrabold text-emerald">
            {stepNumber}
          </span>
          <h2 className="text-base font-extrabold tracking-tight text-ink">{title}</h2>
        </div>
        {subtitle ? <p className="mt-1 text-xs text-ink-muted">{subtitle}</p> : null}
      </div>
      <div className="space-y-5 p-5 sm:p-6">{children}</div>
    </section>
  );
}

export function RegistrationFormShell({ children, summaryRail }: { children: ReactNode; summaryRail: ReactNode }) {
  return (
    <div className="mx-auto grid w-full max-w-5xl grid-cols-1 gap-6 px-4 py-6 lg:grid-cols-[minmax(0,1fr)_292px] sm:px-6">
      <div className="space-y-6">{children}</div>
      <aside className="lg:sticky lg:top-6 lg:self-start">{summaryRail}</aside>
    </div>
  );
}

export function RadioCardGroup<T extends string>({
  name, value, options, onChange,
}: {
  name: string; value: T | ''; options: Array<{ value: T; label: string; description?: string }>; onChange: (next: T) => void;
}) {
  return (
    <div role="radiogroup" className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
      {options.map((opt) => (
        <label
          key={opt.value}
          className={[
            'flex min-h-[46px] cursor-pointer items-center gap-2.5 rounded-xl border px-3.5 py-2.5 text-sm transition-colors',
            value === opt.value ? 'border-emerald bg-[#F2F7FE] font-bold text-ink' : 'border-rule bg-surface text-ink',
          ].join(' ')}
        >
          <input type="radio" name={name} value={opt.value} checked={value === opt.value} onChange={() => onChange(opt.value)} className="h-4 w-4 accent-emerald" />
          <div>
            <span className="block">{opt.label}</span>
            {opt.description ? <span className="block text-xs font-normal text-ink-muted">{opt.description}</span> : null}
          </div>
        </label>
      ))}
    </div>
  );
}

export function AdminModalDialog({
  open, title, onClose, size = 'lg', children,
}: {
  open: boolean; title: string; onClose: () => void; size?: 'md' | 'lg' | 'studio'; children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    else if (!open && el.open) el.close();
  }, [open]);

  const widthCls = size === 'studio' ? 'max-w-6xl' : size === 'md' ? 'max-w-md' : 'max-w-2xl';
  return (
    <dialog
      ref={ref} aria-labelledby={titleId} onClose={onClose}
      onClick={(e) => { if (e.target === ref.current) onClose(); }}
      className={`kpl-dialog m-auto w-[calc(100vw-1.5rem)] ${widthCls} rounded-2xl border border-rule bg-surface p-0 text-ink shadow-xl`}
    >
      <div className="onfees-accent-bar" />
      <div className="flex items-center justify-between border-b border-rule px-5 py-4">
        <h2 id={titleId} className="text-base font-extrabold text-ink">{title}</h2>
        <button type="button" onClick={onClose} className="rounded-lg border border-rule px-2.5 py-1 text-xs font-semibold">Close</button>
      </div>
      <div className="max-h-[80dvh] overflow-y-auto p-5">{children}</div>
    </dialog>
  );
}

export interface DynamicSection {
  id: string;
  title: string;
  fields: Array<{ key: string; label: string; type: 'text' | 'textarea' | 'number' | 'select' | 'radio' | 'date' | 'phone' | 'email'; required?: boolean; options?: Array<{ value: string; label: string }> }>;
}

/** Universal configuration-driven form renderer supporting live paid/free checkout & Split-Studio preview. */
export function DynamicFormRenderer({
  formName, entryFeePaise, sections, mode = 'live', onSubmit,
}: {
  formName: string; entryFeePaise: number; sections: DynamicSection[]; mode?: 'live' | 'preview';
  onSubmit?: (data: Record<string, unknown>, paymentMode: SelectablePaymentMode, honeypot: string) => void;
}) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [payMode, setPayMode] = useState<SelectablePaymentMode>('UPI');
  const [honeypot, setHoneypot] = useState('');

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); if (mode === 'live' && onSubmit) onSubmit(values, payMode, honeypot); }}
      className="space-y-6"
    >
      <input type="text" name="website" value={honeypot} onChange={(e) => setHoneypot(e.target.value)} tabIndex={-1} autoComplete="off" className="sr-only" aria-hidden="true" />
      <RegistrationFormShell
        summaryRail={
          <div className="rounded-2xl border border-rule bg-surface p-5">
            <p className="text-xs font-bold uppercase tracking-wider text-emerald">Summary</p>
            <p className="mt-1 text-sm font-extrabold text-ink">{formName}</p>
            <p className="tabular-mono mt-2 text-lg font-extrabold text-emerald">
              {entryFeePaise === 0 ? 'Free Registration' : formatRupeesFromPaise(entryFeePaise)}
            </p>
          </div>
        }
      >
        {sections.map((sec, idx) => (
          <RegistrationSectionCard key={sec.id} stepNumber={String(idx + 1).padStart(2, '0')} title={sec.title}>
            {sec.fields.map((f) => (
              <div key={f.key} className="space-y-1.5">
                <label className="block text-sm font-semibold text-ink">{f.label}{f.required ? ' *' : ''}</label>
                {f.type === 'select' ? (
                  <select className="kpl-input" value={values[f.key] ?? ''} onChange={(e) => setValues((p) => ({ ...p, [f.key]: e.target.value }))}>
                    <option value="">Select…</option>
                    {(f.options ?? []).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>
                ) : f.type === 'radio' ? (
                  <RadioCardGroup name={f.key} value={values[f.key] ?? ''} options={f.options ?? []} onChange={(v) => setValues((p) => ({ ...p, [f.key]: v }))} />
                ) : (
                  <input type={f.type === 'phone' ? 'tel' : f.type} required={f.required} className="kpl-input" value={values[f.key] ?? ''} onChange={(e) => setValues((p) => ({ ...p, [f.key]: e.target.value }))} />
                )}
              </div>
            ))}
          </RegistrationSectionCard>
        ))}
        {entryFeePaise > 0 ? (
          <RegistrationSectionCard stepNumber={String(sections.length + 1).padStart(2, '0')} title="Payment Method">
            <PaymentModeSelector baseFeePaise={entryFeePaise} value={payMode} onChange={setPayMode} />
          </RegistrationSectionCard>
        ) : null}
        <button type="submit" disabled={mode === 'preview'} className="min-h-[48px] w-full rounded-xl bg-emerald px-6 py-3 text-sm font-extrabold text-white hover:bg-emerald-dark disabled:opacity-60">
          {entryFeePaise === 0 ? 'Confirm Free Registration' : 'Proceed to Secure Payment'}
        </button>
      </RegistrationFormShell>
    </form>
  );
}
```


---

## 5. `PoweredByOnFees.tsx`, `branding.py` Consent Hash & `kpl_constants.py` Availability Engine

```tsx
// frontend/src/components/PoweredByOnFees.tsx
export function PoweredByOnFees({
  logoUrl = '/api/v1/assets/logo?v=onfees',
  variant = 'default',
}: {
  logoUrl?: string;
  variant?: 'default' | 'dark' | 'compact';
}) {
  if (variant === 'dark') {
    return (
      <div className="inline-flex items-center gap-2 rounded-md border border-white/15 bg-white/8 px-2.5 py-1.5 text-[11px] font-medium text-[#C8DAF2]">
        <span>Powered by</span>
        <span className="inline-flex items-center rounded-[4px] bg-white px-2 py-0.5 shadow-xs">
          <img src={logoUrl} alt="OnFees" height={16} className="h-3.5 w-auto object-contain" />
        </span>
      </div>
    );
  }
  if (variant === 'compact') {
    return (
      <div className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-muted">
        <span>Powered by</span>
        <img src={logoUrl} alt="OnFees" height={16} className="h-3.5 w-auto object-contain" />
      </div>
    );
  }
  return (
    <div className="inline-flex items-center gap-2 rounded-full border border-rule bg-surface px-3 py-1 text-xs font-medium text-ink-muted shadow-2xs">
      <span>Powered by</span>
      <img src={logoUrl} alt="OnFees" height={18} className="h-4 w-auto object-contain" />
    </div>
  );
}
```

```python
# backend/app/kpl_constants.py — Single source of truth for sizes & 5-state availability window
from datetime import UTC, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
ADULT_TSHIRT_SIZES: tuple[str, ...] = ("S", "M", "L", "XL", "XXL")
KIDS_TSHIRT_SIZES: tuple[str, ...] = ("24", "26", "28", "30", "32", "34", "XS", "S", "M")
KIDS_STANDARDS: tuple[str, ...] = ("5", "6", "7", "8", "9", "10")


def evaluate_category_availability(
    category: object, *, confirmed_count: int = 0, now: datetime | None = None
) -> tuple[bool, str, str | None]:
    """Returns (effective_is_open, status, reason) where status in {'OPEN','CLOSED','NOT_STARTED','ENDED','FULL'}."""
    check_now = (now.astimezone(UTC) if now and now.tzinfo else now.replace(tzinfo=UTC)) if now else datetime.now(UTC)
    name = str(getattr(category, "name", "Category"))
    if not getattr(category, "is_open", True):
        return False, "CLOSED", f"Registrations are currently closed for {name}."
    opens_at = getattr(category, "opens_at", None)
    if opens_at and check_now < (opens_at.astimezone(UTC) if opens_at.tzinfo else opens_at.replace(tzinfo=UTC)):
        return False, "NOT_STARTED", f"Registrations for {name} have not opened yet."
    closes_at = getattr(category, "closes_at", None)
    if closes_at and check_now > (closes_at.astimezone(UTC) if closes_at.tzinfo else closes_at.replace(tzinfo=UTC)):
        return False, "ENDED", f"Registrations for {name} have closed."
    max_regs = getattr(category, "max_registrations", None)
    if max_regs is not None and confirmed_count >= int(max_regs):
        return False, "FULL", f"All {int(max_regs)} confirmed spots for {name} are filled."
    return True, "OPEN", None
```
