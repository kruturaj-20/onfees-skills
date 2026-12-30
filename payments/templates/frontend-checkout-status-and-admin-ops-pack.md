# Payment Starter Pack 4 — Complete Frontend Checkout, `PaymentModeSelector`, `PaymentStatusPage`, `MockCheckoutPanel`, Runtime Switcher, 30s Bank Vault, Batch Settle & Admin Payment Engine

> **Back to Payments Master:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Reference:** [Ref 05 — Frontend Checkout & Admin Ops](../references/05-frontend-checkout-status-admin-ops-and-testing.md)

Complete, copy-paste-ready React 19 + TypeScript + Tailwind CSS v4 components covering the entire payer checkout journey, realistic mock gateway modal, post-redirect status recovery, and Admin Treasury / Payment Engine operations.

---

## 1. Zero-Float Fee Preview & Host-Allowlisted Easebuzz Redirect (`lib/feePreview.ts`, `lib/easebuzz.ts`)

```typescript
// frontend/src/lib/feePreview.ts
export type SelectablePaymentMode = 'UPI' | 'NETBANKING' | 'DEBIT_CARD' | 'CREDIT_CARD';

export interface ModeFeeRuleConfig {
  type: 'FLAT' | 'PERCENTAGE';
  label?: string;
  flat_amount?: string;
  percent?: string;
}
export interface PublicFeeConfig {
  fee_bearer?: 'PAYER' | 'MERCHANT';
  gst_percent?: string;
  modes?: Partial<Record<SelectablePaymentMode | 'DEFAULT', ModeFeeRuleConfig>>;
}

const FALLBACK_RULES: Record<SelectablePaymentMode, ModeFeeRuleConfig> = {
  UPI: { type: 'FLAT', label: 'UPI (₹5 + 18% GST)', flat_amount: '5.00' },
  NETBANKING: { type: 'FLAT', label: 'NetBanking (₹15 + 18% GST)', flat_amount: '15.00' },
  DEBIT_CARD: { type: 'PERCENTAGE', label: '1.5% + 18% GST', percent: '1.50' },
  CREDIT_CARD: { type: 'PERCENTAGE', label: '1.5% + 18% GST', percent: '1.50' },
};

export function formatRupeesFromPaise(paise: number): string {
  const rupees = Math.floor(paise / 100);
  const rem = Math.abs(paise % 100);
  const base = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(rupees);
  return rem === 0 ? `₹${base}` : `₹${base}.${String(rem).padStart(2, '0')}`;
}

export function parseDecimalHundredths(raw: string | number | null | undefined): number {
  const m = /^(\d+)(?:\.(\d+))?$/.exec(String(raw ?? '').trim());
  if (!m) return 0;
  const frac = (m[2] ?? '').padEnd(3, '0');
  return Number(m[1]) * 100 + Number(frac.slice(0, 2)) + (Number(frac[2]) >= 5 ? 1 : 0);
}

export function computeConvenienceFeePreview(baseFeePaise: number, mode: SelectablePaymentMode, feeConfig?: PublicFeeConfig | null) {
  const rule = feeConfig?.modes?.[mode] ?? feeConfig?.modes?.DEFAULT ?? FALLBACK_RULES[mode];
  const gstStr = feeConfig?.gst_percent ?? '18.00';
  const bearer = feeConfig?.fee_bearer ?? 'PAYER';
  if (baseFeePaise <= 0 || bearer === 'MERCHANT') {
    return { mode, baseFeePaise, platformFeePaise: 0, gstOnFeePaise: 0, convenienceFeePaise: 0, totalPayablePaise: baseFeePaise, gstPercentLabel: `${parseDecimalHundredths(gstStr) / 100}%`, ruleLabel: rule.label ?? mode };
  }
  const gstBps = parseDecimalHundredths(gstStr);
  const platformFeePaise = rule.type === 'FLAT'
    ? parseDecimalHundredths(rule.flat_amount)
    : Math.floor((baseFeePaise * parseDecimalHundredths(rule.percent) + 5000) / 10000);
  const gstOnFeePaise = Math.floor((platformFeePaise * gstBps + 5000) / 10000);
  const convenienceFeePaise = platformFeePaise + gstOnFeePaise;
  return {
    mode, baseFeePaise, platformFeePaise, gstOnFeePaise, convenienceFeePaise,
    totalPayablePaise: baseFeePaise + convenienceFeePaise,
    gstPercentLabel: `${gstBps / 100}%`, ruleLabel: rule.label ?? mode,
  };
}
```

```typescript
// frontend/src/lib/easebuzz.ts
export type EasebuzzEnv = 'test' | 'prod';
const EASEBUZZ_HOSTS: Record<EasebuzzEnv, string> = { test: 'https://testpay.easebuzz.in/pay', prod: 'https://pay.easebuzz.in/pay' };
const ALLOWED_PREFIXES = ['https://pay.easebuzz.in/pay/', 'https://testpay.easebuzz.in/pay/'] as const;

export function redirectToEasebuzzCheckout(params: { accessKey: string; env?: EasebuzzEnv; checkoutUrl?: string | null }): void {
  const base = EASEBUZZ_HOSTS[params.env ?? 'test'] ?? EASEBUZZ_HOSTS.test;
  const candidate = params.checkoutUrl?.trim() || `${base}/${encodeURIComponent(params.accessKey.trim())}`;
  if (!ALLOWED_PREFIXES.some((prefix) => candidate.startsWith(prefix))) {
    throw new Error('Blocked untrusted Easebuzz checkout redirect URL.');
  }
  window.location.assign(candidate);
}
```

---

## 2. Dynamic-Config `PaymentModeSelector.tsx`

```tsx
import { useId } from 'react';
import { computeConvenienceFeePreview, formatRupeesFromPaise, type PublicFeeConfig, type SelectablePaymentMode } from '../lib/feePreview';

const OPTIONS: ReadonlyArray<{ value: SelectablePaymentMode; title: string; subtitle: string }> = [
  { value: 'UPI', title: 'UPI', subtitle: 'GPay, PhonePe, Paytm, BHIM' },
  { value: 'NETBANKING', title: 'NetBanking', subtitle: 'All major Indian banks' },
  { value: 'DEBIT_CARD', title: 'Debit Card', subtitle: 'Visa, Mastercard, RuPay' },
  { value: 'CREDIT_CARD', title: 'Credit Card', subtitle: 'Visa, Mastercard, Amex' },
];

export function PaymentModeSelector({
  baseFeePaise, entryFeeLabel = 'Entry Fee', feeConfig, value, onChange, disabled = false, hideBreakdownOnDesktop = false,
}: {
  baseFeePaise: number; entryFeeLabel?: string; feeConfig?: PublicFeeConfig | null;
  value: SelectablePaymentMode; onChange: (mode: SelectablePaymentMode) => void;
  disabled?: boolean; hideBreakdownOnDesktop?: boolean;
}) {
  const uid = useId();
  if (baseFeePaise <= 0) return null;
  const active = computeConvenienceFeePreview(baseFeePaise, value, feeConfig);

  return (
    <div className="space-y-4">
      <fieldset className="m-0 space-y-2.5 border-0 p-0">
        <legend className="text-sm font-semibold text-ink">Select Payment Mode <span className="text-crimson">*</span></legend>
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          {OPTIONS.map((opt) => {
            const inputId = `${uid}-${opt.value}`;
            const selected = value === opt.value;
            const prev = computeConvenienceFeePreview(baseFeePaise, opt.value, feeConfig);
            return (
              <div key={opt.value} className="relative">
                <input id={inputId} type="radio" name={`${uid}-mode`} value={opt.value} checked={selected} disabled={disabled} onChange={() => onChange(opt.value)} className="peer sr-only" />
                <label htmlFor={inputId} className={['flex min-h-[58px] cursor-pointer items-center justify-between gap-2.5 rounded-xl border-[1.5px] px-3.5 py-2.5 transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-emerald', selected ? 'border-emerald bg-[#EDF3FC]' : 'border-rule bg-surface hover:border-emerald/60'].join(' ')}>
                  <span>
                    <span className="block text-sm font-bold text-ink">{opt.title}</span>
                    <span className="block text-xs text-ink-muted">{opt.subtitle}</span>
                  </span>
                  <span className="shrink-0 text-right">
                    <span className="tabular-mono block text-xs font-extrabold text-emerald">
                      {prev.convenienceFeePaise === 0 ? '₹0 fee' : `+${formatRupeesFromPaise(prev.convenienceFeePaise)}`}
                    </span>
                    <span className="block text-[11px] text-ink-muted">Incl. {prev.gstPercentLabel} GST</span>
                  </span>
                </label>
              </div>
            );
          })}
        </div>
      </fieldset>
      <dl className={['space-y-2 rounded-xl border border-rule bg-ivory px-4 py-3.5 text-xs', hideBreakdownOnDesktop ? 'lg:hidden' : ''].join(' ')}>
        <div className="flex justify-between"><dt className="text-ink-muted">{entryFeeLabel}</dt><dd className="tabular-mono font-semibold text-ink">{formatRupeesFromPaise(active.baseFeePaise)}</dd></div>
        <div className="flex justify-between"><dt className="text-ink-muted">Convenience ({formatRupeesFromPaise(active.platformFeePaise)} + {formatRupeesFromPaise(active.gstOnFeePaise)} GST)</dt><dd className="tabular-mono font-semibold text-ink">+{formatRupeesFromPaise(active.convenienceFeePaise)}</dd></div>
        <div className="flex justify-between border-t border-dashed border-rule-strong pt-2 text-sm font-bold"><dt>Total Payable</dt><dd className="tabular-mono text-emerald">{formatRupeesFromPaise(active.totalPayablePaise)}</dd></div>
      </dl>
    </div>
  );
}
```

---

## 3. 6-State Post-Redirect `PaymentStatusPage.tsx`

```tsx
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { formatRupeesFromPaise } from '../lib/feePreview';

export type UiPaymentStatus = 'SUCCESS' | 'PENDING' | 'FAILED' | 'USER_CANCELLED' | 'EXPIRED' | 'ERROR';
export interface PaymentStatusResponse {
  txnid: string; transaction_uuid?: string | null; title: string;
  payment_status: Exclude<UiPaymentStatus, 'ERROR'>; gateway_status_raw?: string | null; failure_reason?: string | null;
  amount_paise: number; selected_payment_mode: string; receipt_no?: number | null;
  success_url?: string | null; retry_url: string;
  sub_orders: Array<{ item_slug: string; title: string; participant_name: string; line_total_paise: number }>;
}

function normalizeStatus(raw: string | null): UiPaymentStatus {
  const v = (raw ?? '').trim().toLowerCase();
  if (['success', 'confirmed', 'paid'].includes(v)) return 'SUCCESS';
  if (['pending', 'processing'].includes(v)) return 'PENDING';
  if (['cancelled', 'user_cancelled', 'usercancelled'].includes(v)) return 'USER_CANCELLED';
  if (['expired', 'timeout'].includes(v)) return 'EXPIRED';
  return v === 'error' ? 'ERROR' : 'FAILED';
}

export function PaymentStatusPage({ fetchStatus }: { fetchStatus: (txnid: string, refresh: boolean) => Promise<PaymentStatusResponse> }) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const txnid = (params.get('txnid') ?? '').trim();
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [liveOverride, setLiveOverride] = useState<PaymentStatusResponse | null>(null);

  const query = useQuery({ queryKey: ['payment-status', txnid], queryFn: () => fetchStatus(txnid, false), enabled: Boolean(txnid), retry: 1 });
  const data = liveOverride ?? query.data ?? null;
  const status: UiPaymentStatus = data ? data.payment_status : normalizeStatus(params.get('status'));
  const reason = data?.failure_reason || params.get('reason') || null;
  const retryUrl = data?.retry_url || (params.get('slug') ? `/register/${params.get('slug')}?payment=failed` : '/');

  const handleRefreshLive = async () => {
    if (!txnid || refreshing) return;
    setRefreshing(true); setRefreshError(null);
    try {
      const fresh = await fetchStatus(txnid, true);
      setLiveOverride(fresh);
      if (fresh.payment_status === 'SUCCESS' && fresh.success_url) navigate(fresh.success_url, { replace: true });
    } catch (err) {
      setRefreshError(err instanceof Error ? err.message : 'Unable to reach gateway right now.');
    } finally { setRefreshing(false); }
  };

  return (
    <main className="mx-auto w-full max-w-xl px-4 py-10">
      <section data-payment-status={status} className="rounded-xl border border-rule bg-surface p-6 shadow-xs">
        <span className="inline-flex rounded-full bg-ivory-muted px-3 py-1 text-xs font-bold uppercase tracking-wider text-ink">{status.replace('_', ' ')}</span>
        <h1 className="mt-3 text-2xl font-bold text-ink">
          {status === 'SUCCESS' ? 'Payment Verified' : status === 'PENDING' ? 'Awaiting Bank / UPI Confirmation' : 'Payment Not Completed'}
        </h1>
        <p className="mt-2 text-sm text-ink-muted">
          {status === 'PENDING' ? 'Please do not pay again immediately. Click Check Payment Status Now in 30–60 seconds to re-verify directly with Easebuzz.' : status === 'SUCCESS' ? 'Your payment is confirmed and your official receipt is ready.' : 'No payment was confirmed. Your details are saved so you can retry cleanly.'}
        </p>
        {reason ? <p className="mt-3 rounded-lg border border-rule bg-ivory px-3 py-2 text-xs text-ink">Gateway message: {reason}</p> : null}
        {refreshError ? <p role="alert" className="mt-3 text-xs font-semibold text-crimson">{refreshError}</p> : null}
        <dl className="mt-5 space-y-2 rounded-lg border border-rule bg-ivory p-4 text-xs">
          {txnid ? <div className="flex justify-between"><dt className="text-ink-muted">Transaction ID</dt><dd className="tabular-mono font-semibold text-ink">{txnid}</dd></div> : null}
          {data?.transaction_uuid ? <div className="flex justify-between"><dt className="text-ink-muted">Payment Ref (PT)</dt><dd className="tabular-mono text-ink">{data.transaction_uuid.slice(0, 8).toUpperCase()}</dd></div> : null}
          {data && data.amount_paise > 0 ? <div className="flex justify-between border-t border-rule pt-2 text-sm font-bold"><dt>Total Payable</dt><dd className="tabular-mono text-emerald">{formatRupeesFromPaise(data.amount_paise)}</dd></div> : null}
        </dl>
        {data && data.sub_orders.length > 0 ? (
          <ul className="mt-3 space-y-1 rounded-lg border border-rule bg-ivory p-3 text-xs">
            {data.sub_orders.map((s, i) => (
              <li key={`${s.item_slug}-${i}`} className="flex justify-between gap-2"><span className="truncate text-ink">{s.title} — {s.participant_name}</span><span className="tabular-mono font-semibold">{formatRupeesFromPaise(s.line_total_paise)}</span></li>
            ))}
          </ul>
        ) : null}
        <div className="mt-6 flex flex-wrap gap-2.5">
          {status === 'SUCCESS' && data?.success_url ? <Link to={data.success_url} className="inline-flex min-h-[44px] flex-1 items-center justify-center rounded-md bg-emerald px-4 text-sm font-semibold text-white">View Receipt {data.receipt_no ? `(#${data.receipt_no})` : ''}</Link> : null}
          {status === 'PENDING' && txnid ? <button type="button" disabled={refreshing} onClick={handleRefreshLive} className="inline-flex min-h-[44px] flex-1 cursor-pointer items-center justify-center rounded-md bg-emerald px-4 text-sm font-semibold text-white disabled:opacity-60">{refreshing ? 'Checking with Easebuzz…' : 'Check Payment Status Now'}</button> : null}
          {status !== 'SUCCESS' && status !== 'PENDING' ? <Link to={retryUrl} className="inline-flex min-h-[44px] flex-1 items-center justify-center rounded-md bg-emerald px-4 text-sm font-semibold text-white">Retry Payment</Link> : null}
          <Link to="/recover" className="inline-flex min-h-[44px] items-center justify-center rounded-md border border-rule-strong px-4 text-sm font-semibold text-ink">Recover Receipt</Link>
        </div>
      </section>
    </main>
  );
}
```

---

## 4. Complete Interactive `MockCheckoutPanel.tsx` (`<dialog>`, UPI / Card 3DS OTP / NetBanking + Pending Simulation)

```tsx
import { useEffect, useId, useRef, useState } from 'react';
import { computeConvenienceFeePreview, formatRupeesFromPaise, type PublicFeeConfig, type SelectablePaymentMode } from '../lib/feePreview';

export function MockCheckoutPanel({
  txnid, title, payerName, baseFeePaise, initialMode = 'UPI', feeConfig, busy,
  onSimulateSuccess, onSimulateFailure, onSimulatePending, onCancel,
}: {
  txnid: string; title: string; payerName: string; baseFeePaise: number;
  initialMode?: SelectablePaymentMode; feeConfig?: PublicFeeConfig | null; busy: boolean;
  onSimulateSuccess: (mode: SelectablePaymentMode) => void;
  onSimulateFailure: () => void; onSimulatePending?: () => void; onCancel: () => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const uid = useId();
  const [mode, setMode] = useState<SelectablePaymentMode>(initialMode);
  const [stage, setStage] = useState<'method' | 'card-otp' | 'processing'>('method');
  const [otp, setOtp] = useState('');
  const [otpErr, setOtpErr] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(599);

  const fee = computeConvenienceFeePreview(baseFeePaise, mode, feeConfig);
  const totalFmt = formatRupeesFromPaise(fee.totalPayablePaise);

  useEffect(() => {
    const el = dialogRef.current;
    if (el && !el.open) el.showModal();
    return () => { if (el?.open) el.close(); };
  }, []);

  useEffect(() => {
    const id = window.setInterval(() => setSeconds((s) => (s > 0 ? s - 1 : 0)), 1000);
    return () => window.clearInterval(id);
  }, []);

  const authorize = () => {
    if (busy || stage === 'processing') return;
    setStage('processing');
    window.setTimeout(() => onSimulateSuccess(mode), 500);
  };

  return (
    <dialog ref={dialogRef} onCancel={(e) => { e.preventDefault(); if (!busy) onCancel(); }} className="m-auto w-[min(96vw,740px)] overflow-hidden rounded-2xl border-0 bg-surface p-0 shadow-2xl">
      <div className="grid grid-cols-1 md:grid-cols-[240px_1fr]">
        <aside className="bg-stadium p-5 text-white space-y-4">
          <div>
            <p className="text-[11px] font-bold uppercase tracking-wider text-gold">Test Gateway</p>
            <h2 className="mt-0.5 text-sm font-extrabold">{title}</h2>
            <p className="mt-1 text-xs text-white/80">{payerName} · <span className="tabular-mono">{txnid}</span></p>
          </div>
          <div className="rounded-xl border border-white/15 bg-white/10 p-3 text-xs space-y-1">
            <div className="flex justify-between"><span>Base</span><span className="tabular-mono">{formatRupeesFromPaise(fee.baseFeePaise)}</span></div>
            <div className="flex justify-between"><span>Convenience + GST</span><span className="tabular-mono">+{formatRupeesFromPaise(fee.convenienceFeePaise)}</span></div>
            <div className="flex justify-between border-t border-white/15 pt-1.5 text-base font-extrabold text-gold"><span>Total</span><span className="tabular-mono">{totalFmt}</span></div>
          </div>
          <div role="tablist" className="space-y-1.5">
            {(['UPI', 'NETBANKING', 'DEBIT_CARD', 'CREDIT_CARD'] as const).map((m) => (
              <button key={m} type="button" role="tab" aria-selected={mode === m} disabled={busy || stage === 'processing'} onClick={() => { setMode(m); setStage('method'); }} className={['flex w-full cursor-pointer justify-between rounded-lg px-3 py-2 text-xs font-bold', mode === m ? 'bg-white text-stadium' : 'bg-white/10 text-white hover:bg-white/20'].join(' ')}>
                <span>{m.replace('_', ' ')}</span>
                <span className="tabular-mono">+{formatRupeesFromPaise(computeConvenienceFeePreview(baseFeePaise, m, feeConfig).convenienceFeePaise)}</span>
              </button>
            ))}
          </div>
        </aside>

        <div className="p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-rule pb-3 text-xs">
            <span className="font-bold text-ink">{stage === 'card-otp' ? '3D Secure OTP Verification' : `Pay via ${mode.replace('_', ' ')}`}</span>
            <div className="flex items-center gap-2">
              <span className="tabular-mono rounded bg-ivory-muted px-2 py-0.5 font-semibold text-ink-muted">{String(Math.floor(seconds / 60)).padStart(2, '0')}:{String(seconds % 60).padStart(2, '0')}</span>
              <button type="button" disabled={busy} onClick={onCancel} aria-label="Close" className="h-8 w-8 cursor-pointer rounded-md border border-rule font-bold">×</button>
            </div>
          </div>

          {stage === 'processing' || busy ? (
            <div role="status" aria-live="polite" className="py-12 text-center text-sm font-semibold text-ink">Verifying Easebuzz SHA-512 signature & allocating receipt…</div>
          ) : stage === 'card-otp' ? (
            <form onSubmit={(e) => { e.preventDefault(); if (otp.length !== 6) { setOtpErr('Enter 6-digit OTP (demo: 123456).'); return; } authorize(); }} className="space-y-4">
              <p id={`${uid}-otp-hint`} className="text-xs text-ink-muted">Enter the 6-digit demo OTP (123456).</p>
              <input id={`${uid}-otp`} inputMode="numeric" autoComplete="one-time-code" maxLength={6} aria-describedby={`${uid}-otp-hint`} value={otp} onChange={(e) => { setOtp(e.target.value.replace(/\D/g, '').slice(0, 6)); setOtpErr(null); }} className="kpl-input tabular-mono text-center text-lg font-bold tracking-[0.35em]" placeholder="123456" />
              {otpErr ? <p role="alert" className="text-xs font-semibold text-crimson">{otpErr}</p> : null}
              <button type="submit" className="min-h-[46px] w-full cursor-pointer rounded-xl bg-emerald text-sm font-bold text-white">Verify OTP & Pay {totalFmt}</button>
            </form>
          ) : (
            <div className="space-y-3">
              {mode === 'DEBIT_CARD' || mode === 'CREDIT_CARD' ? (
                <button type="button" onClick={() => { setOtp('123456'); setStage('card-otp'); }} className="min-h-[46px] w-full cursor-pointer rounded-xl bg-emerald text-sm font-bold text-white">Continue to 3D Secure OTP ({totalFmt})</button>
              ) : (
                <button type="button" onClick={authorize} className="min-h-[46px] w-full cursor-pointer rounded-xl bg-emerald text-sm font-bold text-white">Authorize & Pay {totalFmt} ({mode})</button>
              )}
              {onSimulatePending ? <button type="button" onClick={onSimulatePending} className="min-h-[42px] w-full cursor-pointer rounded-xl border border-rule-strong text-xs font-semibold text-ink">Simulate Bank / UPI Pending</button> : null}
              <button type="button" onClick={onSimulateFailure} className="min-h-[42px] w-full cursor-pointer rounded-xl border border-crimson/50 text-xs font-semibold text-crimson">Simulate Payment Failure / Cancel</button>
            </div>
          )}
        </div>
      </div>
    </dialog>
  );
}
```

---

## 5. Admin Runtime Switcher, 30s Bank Vault Reveal & Batch Settle Components

```tsx
// RuntimePaymentModeCard + useAutoHideVaultReveal + BatchSettleModal
import { useEffect, useState } from 'react';
export type PaymentTargetEnv = 'beta' | 'production';

export function RuntimePaymentModeCard({
  initialUseMock, initialTargetEnv, mockToggleAllowed, betaKeysReady, prodKeysReady, saving, error, onSave,
}: {
  initialUseMock: boolean; initialTargetEnv: PaymentTargetEnv; mockToggleAllowed: boolean;
  betaKeysReady: boolean; prodKeysReady: boolean; saving: boolean; error: string | null;
  onSave: (payload: { use_mock_payment: boolean; payment_target_env: PaymentTargetEnv }) => void;
}) {
  const [useMock, setUseMock] = useState(mockToggleAllowed ? initialUseMock : false);
  const [targetEnv, setTargetEnv] = useState<PaymentTargetEnv>(mockToggleAllowed ? initialTargetEnv : 'production');
  const dirty = useMock !== initialUseMock || targetEnv !== initialTargetEnv;
  return (
    <section className="rounded-lg border border-rule bg-surface p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-3">
        <div>
          <h2 className="text-base font-bold text-ink">Payment Type (Mock / Beta / Production)</h2>
          <p className="text-xs text-ink-muted">Switch live between built-in Mock panel and Easebuzz Beta/Production split redirect.</p>
        </div>
        <span className="rounded-full border border-rule px-3 py-1 text-xs font-bold text-ink">
          Active: {useMock ? 'Mock Payment' : targetEnv === 'production' ? 'Production (Easebuzz Live)' : 'Beta (Easebuzz Test)'}
        </span>
      </div>
      {error ? <p role="alert" className="rounded-md border border-crimson/30 bg-crimson-tint px-3 py-2 text-xs font-semibold text-crimson">{error}</p> : null}
      <label className="flex items-center justify-between gap-3 rounded-lg border border-rule bg-ivory p-3.5 cursor-pointer">
        <span>
          <span className="block text-sm font-bold text-ink">Use Mock Payment</span>
          <span className="block text-xs text-ink-muted">{!mockToggleAllowed ? 'Locked OFF in Production (APP_ENV=production).' : useMock ? 'Simulated test modal active.' : 'Redirects to chosen Easebuzz environment.'}</span>
        </span>
        <input type="checkbox" role="switch" disabled={!mockToggleAllowed} checked={useMock} onChange={(e) => setUseMock(e.target.checked)} className="h-5 w-5 accent-emerald" />
      </label>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {([
          { id: 'beta', title: 'Beta (Easebuzz Test)', host: 'https://testpay.easebuzz.in/pay/...', ready: betaKeysReady, locked: !mockToggleAllowed },
          { id: 'production', title: 'Production (Easebuzz Live)', host: 'https://pay.easebuzz.in/pay/...', ready: prodKeysReady, locked: false },
        ] as const).map((opt) => (
          <label key={opt.id} className="flex items-start gap-3 rounded-lg border border-rule p-3.5 cursor-pointer">
            <input type="radio" name="payment_target_env" disabled={opt.locked} checked={targetEnv === opt.id} onChange={() => setTargetEnv(opt.id)} className="mt-1 accent-emerald" />
            <span className="flex-1 text-xs">
              <span className="flex items-center justify-between font-bold text-ink"><span>{opt.title}</span><span className={opt.ready ? 'text-emerald' : 'text-crimson'}>{opt.ready ? 'Keys Ready' : 'Keys Missing'}</span></span>
              <span className="tabular-mono mt-0.5 block text-ink-muted">{opt.host}</span>
            </span>
          </label>
        ))}
      </div>
      <div className="flex justify-end">
        <button type="button" disabled={!dirty || saving} onClick={() => onSave({ use_mock_payment: useMock, payment_target_env: targetEnv })} className="min-h-[42px] cursor-pointer rounded-md bg-emerald px-4 text-xs font-semibold text-white disabled:opacity-50">
          {saving ? 'Saving…' : 'Save Payment Mode'}
        </button>
      </div>
    </section>
  );
}

export function useAutoHideVaultReveal<T>(ttlSeconds = 30) {
  const [revealed, setRevealed] = useState<T | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const show = (secret: T) => { setRevealed(secret); setSecondsLeft(ttlSeconds); };
  const hide = () => { setRevealed(null); setSecondsLeft(0); };
  useEffect(() => {
    if (!revealed) return;
    if (secondsLeft <= 0) { setRevealed(null); return; }
    const id = window.setTimeout(() => setSecondsLeft((s) => s - 1), 1000);
    return () => window.clearTimeout(id);
  }, [revealed, secondsLeft]);
  useEffect(() => () => setRevealed(null), []);
  return { revealed, secondsLeft, show, hide };
}

export function BatchSettleForm({
  busy, onSubmit,
}: {
  busy: boolean;
  onSubmit: (payload: { payment_method: 'EASEBUZZ' | 'CASH' | 'CHEQUE' | 'ALL_UNSETTLED'; settlement_reference: string }) => void;
}) {
  const [channel, setChannel] = useState<'EASEBUZZ' | 'CASH' | 'CHEQUE' | 'ALL_UNSETTLED'>('EASEBUZZ');
  const [ref, setRef] = useState('');
  const [err, setErr] = useState<string | null>(null);
  return (
    <form onSubmit={(e) => { e.preventDefault(); if (ref.trim().length < 3) { setErr('Enter valid UTR / deposit reference.'); return; } onSubmit({ payment_method: channel, settlement_reference: ref.trim() }); }} className="space-y-4">
      <select value={channel} onChange={(e) => setChannel(e.target.value as typeof channel)} className="kpl-input">
        <option value="EASEBUZZ">Easebuzz Online (Unsettled)</option>
        <option value="CASH">Cash (Pending Deposit)</option>
        <option value="CHEQUE">Cheque (Pending Deposit)</option>
        <option value="ALL_UNSETTLED">All Unsettled Paid Channels</option>
      </select>
      <input value={ref} onChange={(e) => { setRef(e.target.value); setErr(null); }} placeholder="Bank UTR / Settlement Batch Ref" className="kpl-input tabular-mono" />
      {err ? <p role="alert" className="text-xs font-semibold text-crimson">{err}</p> : null}
      <button type="submit" disabled={busy} className="min-h-[44px] w-full cursor-pointer rounded-md bg-emerald text-sm font-semibold text-white disabled:opacity-60">
        {busy ? 'Reconciling…' : 'Mark Batch Settled in Bank'}
      </button>
    </form>
  );
}
```

---

## 6. Admin Payment Engine: PT Inspector, Live S2S Reconcile & Option 4-B Account Routing (`AdminPaymentEnginePanel.tsx`)

```tsx
export interface AdminTxDetail {
  uuid: string; active_txnid: string | null; receipt_no: number | null; status: string;
  payer_name: string; payer_mobile: string; fee_config_version: number; fee_bearer: string;
  reconciliation_note: string | null;
  split_breakdown: Array<{ display_name?: string; account_code?: string; role: string; easebuzz_account_label?: string; amount_inr: string }>;
  attempts: Array<{ attempt_seq: number; txnid: string; status: string; total_payable_inr: string; payment_mode: string; actual_payment_mode: string | null; gateway_error_message: string | null }>;
}

export function TransactionDetailInspector({
  tx, reconciling, onReconcile, onClose,
}: {
  tx: AdminTxDetail; reconciling: boolean; onReconcile: (uuid: string) => void; onClose: () => void;
}) {
  return (
    <div className="space-y-4 text-sm">
      <dl className="grid grid-cols-1 gap-2 rounded-md border border-rule bg-ivory p-3 sm:grid-cols-2">
        <div><dt className="text-[11px] uppercase text-ink-muted">Active txnid</dt><dd className="tabular-mono font-bold text-ink">{tx.active_txnid ?? '—'}</dd></div>
        <div><dt className="text-[11px] uppercase text-ink-muted">Receipt / Status</dt><dd className="tabular-mono font-bold text-emerald">{tx.receipt_no ? `#${tx.receipt_no} · ` : ''}{tx.status}</dd></div>
        <div><dt className="text-[11px] uppercase text-ink-muted">Payer</dt><dd className="text-ink">{tx.payer_name} · {tx.payer_mobile}</dd></div>
        <div><dt className="text-[11px] uppercase text-ink-muted">Fee Schedule</dt><dd className="tabular-mono text-xs text-ink">v{tx.fee_config_version} ({tx.fee_bearer})</dd></div>
      </dl>

      {tx.reconciliation_note ? <div className="rounded-md border border-crimson/35 bg-crimson-tint p-3 text-xs font-semibold text-crimson">{tx.reconciliation_note}</div> : null}

      <div>
        <h3 className="text-xs font-bold uppercase tracking-wider text-ink-muted">Option 4-B Split Settlement Legs</h3>
        <ul className="mt-1.5 divide-y divide-rule rounded-md border border-rule bg-surface text-xs">
          {tx.split_breakdown.map((leg, i) => (
            <li key={i} className="flex justify-between gap-3 px-3 py-2">
              <span><strong>{leg.display_name ?? leg.account_code}</strong> ({leg.role}) — Label: <code className="tabular-mono">{leg.easebuzz_account_label || '—'}</code></span>
              <span className="tabular-mono font-bold text-ink">₹{leg.amount_inr}</span>
            </li>
          ))}
        </ul>
      </div>

      <div>
        <h3 className="text-xs font-bold uppercase tracking-wider text-ink-muted">Append-Only Attempt Ledger ({tx.attempts.length})</h3>
        <ul className="mt-1.5 space-y-2 text-xs">
          {tx.attempts.map((a) => (
            <li key={a.txnid} className="rounded-md border border-rule bg-ivory p-2.5">
              <div className="flex justify-between gap-2">
                <span className="tabular-mono font-bold text-ink">#{a.attempt_seq} · {a.txnid}</span>
                <span className="tabular-mono font-semibold text-emerald">{a.status} · ₹{a.total_payable_inr}</span>
              </div>
              <p className="mt-1 text-ink-muted">Mode: {a.payment_mode}{a.actual_payment_mode ? ` (Actual: ${a.actual_payment_mode})` : ''}</p>
              {a.gateway_error_message ? <p className="mt-1 text-crimson">{a.gateway_error_message}</p> : null}
            </li>
          ))}
        </ul>
      </div>

      <div className="flex justify-end gap-2 pt-2">
        <button type="button" disabled={reconciling} onClick={() => onReconcile(tx.uuid)} className="min-h-[42px] cursor-pointer rounded-md bg-emerald px-4 text-xs font-semibold text-white disabled:opacity-60">
          {reconciling ? 'Checking Easebuzz…' : 'Check Live Gateway Status'}
        </button>
        <button type="button" onClick={onClose} className="min-h-[42px] cursor-pointer rounded-md border border-rule-strong px-4 text-xs font-semibold text-ink">Close</button>
      </div>
    </div>
  );
}
```
