# Template Pack E — PhD UI & Modern Web Guidance (`mwg-*`) CSS + React Workbench Primitives

Drop these exact CSS rules into `frontend/src/index.css` (after `@import "tailwindcss";`) and reuse the React component patterns below to reproduce the exact **OnFees PhD Light-Portal Workbench UI** in any new application.

---

## 1. Complete `mwg-*` Design System CSS (`src/index.css` Extension)

```css
/* ============================================================================
   1. Subgrid Command-Center Cards & Selected Cycle / Urgent Desk States
   ============================================================================ */
.mwg-hub-root :is(h1, h2, h3, h4) { text-wrap: balance; }
.mwg-hub-root :is(p, li) { text-wrap: pretty; }

.mwg-workbench-sheet {
  background-color: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 1rem;
  box-shadow: 0 1px 2px rgb(15 23 42 / 0.03), 0 12px 32px -10px rgb(15 23 42 / 0.06);
}

.mwg-hub-desk-grid {
  display: grid;
  grid-template-columns: repeat(1, minmax(0, 1fr));
  gap: 0.875rem;
}
@media (min-width: 640px) { .mwg-hub-desk-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (min-width: 1024px) { .mwg-hub-desk-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); } }

article.mwg-hub-desk-card {
  display: grid;
  grid-row: span 3;
  grid-template-rows: subgrid;
  row-gap: 0.75rem;
  container-type: inline-size;
  border-radius: 1rem;
  border: 1.5px solid #e2e8f0;
  background-color: #ffffff;
  padding: 1rem 1.125rem;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
article.mwg-hub-desk-card:hover {
  border-color: #cbd5e1;
  box-shadow: 0 6px 16px -6px rgb(15 23 42 / 0.07);
}
article.mwg-hub-desk-card[data-urgent="true"] {
  border-color: var(--desk-border, #fcd34d);
  box-shadow: 0 6px 18px -8px var(--desk-glow, rgb(245 158 11 / 0.2));
}

article.mwg-hub-cycle-card[data-selected="true"] {
  border-color: #4f46e5;
  box-shadow: 0 0 0 3px rgb(79 70 229 / 0.1), 0 12px 28px -10px rgb(79 70 229 / 0.16);
  background-image: linear-gradient(180deg, rgb(238 242 255 / 0.45) 0%, #ffffff 36%);
}

/* ============================================================================
   2. Split-Studio Collapsible Left Rail & Single-Row Scroll-Snap Underline Tabs
   ============================================================================ */
.mwg-split-studio {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-height: 620px;
}
@media (min-width: 1024px) {
  .mwg-split-studio {
    grid-template-columns: 18rem minmax(0, 1fr);
    transition: grid-template-columns 0.18s ease;
  }
  .mwg-split-studio[data-rail-collapsed="true"] {
    grid-template-columns: 3.5rem minmax(0, 1fr);
  }
}

.mwg-rail-btn {
  position: relative;
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.625rem;
  padding: 0.625rem 0.75rem;
  border-radius: 0.625rem;
  font-size: 0.75rem;
  font-weight: 600;
  color: #475569;
  cursor: pointer;
  text-align: left;
  transition: color 0.15s ease, background-color 0.15s ease;
}
.mwg-rail-btn:hover { color: #0f172a; background-color: #f8fafc; }
.mwg-rail-btn[aria-current="true"] { color: #4338ca; background-color: #eef2ff; }
.mwg-rail-btn[aria-current="true"]::before {
  content: "";
  position: absolute;
  inset: 0.375rem auto 0.375rem 0;
  border-inline-start: 3px solid currentColor;
  border-radius: 9999px;
}

.mwg-tablist {
  display: flex;
  flex-wrap: nowrap;
  overflow-x: auto;
  scrollbar-width: none;
  scroll-snap-type: inline proximity;
  gap: 0.125rem;
}
.mwg-tablist::-webkit-scrollbar { display: none; }

.mwg-tab {
  position: relative;
  flex: none;
  scroll-snap-align: start;
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.8rem 1rem;
  font-size: 0.75rem;
  font-weight: 600;
  color: #64748b;
  background: transparent;
  border: 0;
  cursor: pointer;
  white-space: nowrap;
  transition: color 0.15s ease, background-color 0.15s ease;
}
.mwg-tab:hover { color: #0f172a; background-color: rgb(248 250 252 / 0.9); }
.mwg-tab:focus-visible { outline: 2px solid #4f46e5; outline-offset: -2px; border-radius: 0.5rem; }
.mwg-tab[aria-selected="true"] { color: #4338ca; }
.mwg-tab[aria-selected="true"]::after {
  content: "";
  position: absolute;
  inset: auto 0.625rem 0 0.625rem;
  border-block-end: 3px solid currentColor;
  border-radius: 9999px 9999px 0 0;
}

/* ============================================================================
   3. @container Sticky-to-Stacked Responsive Data Table
   ============================================================================ */
.mwg-table-wrapper {
  overflow: auto;
  max-inline-size: 100%;
  max-block-size: min(620px, 76vh);
  container-type: inline-size;
  border: 1px solid #e2e8f0;
  border-radius: 0.875rem;
  background-color: #ffffff;
}
.mwg-table-wrapper > table { width: 100%; border-collapse: separate; border-spacing: 0; }
.mwg-table-wrapper > table > thead { position: sticky; inset-block-start: 0; z-index: 2; background-color: #f8fafc; }
.mwg-table-wrapper > table > tbody th[scope="row"] {
  position: sticky;
  inset-inline-start: 0;
  z-index: 1;
  background-color: #ffffff;
  text-align: left;
}
.mwg-table-wrapper > table > tbody tr:hover th[scope="row"],
.mwg-table-wrapper > table > tbody tr:hover td { background-color: #f8fafc; }

@container (width < 640px) {
  .mwg-table-wrapper > table,
  .mwg-table-wrapper > table > thead,
  .mwg-table-wrapper > table > tbody,
  .mwg-table-wrapper > table > tbody > tr,
  .mwg-table-wrapper > table > tbody th,
  .mwg-table-wrapper > table > tbody td { display: block; }
  .mwg-table-wrapper > table > thead { display: none; }
  .mwg-table-wrapper > table > tbody > tr {
    margin: 0.75rem;
    border: 1px solid #cbd5e1;
    border-radius: 0.75rem;
    overflow: clip;
  }
  .mwg-table-wrapper > table > tbody th[scope="row"] {
    position: sticky;
    inset-block-start: 0;
    z-index: 2;
    background-color: #f1f5f9;
    padding: 0.625rem 0.875rem;
  }
  .mwg-table-wrapper > table > tbody td {
    padding: 0.5rem 0.875rem;
    border-block-start: 1px solid #f1f5f9;
  }
  .mwg-table-wrapper > table > tbody td[data-col-label]::before {
    content: attr(data-col-label) ": ";
    font-weight: 700;
    color: #475569;
  }
}

/* ============================================================================
   4. Top-Layer <dialog> Modals, Right Slide-Over Dossier & Tethered [popover]
   ============================================================================ */
dialog.mwg-modal {
  border: 1px solid #e2e8f0;
  border-radius: 1.25rem;
  padding: 0;
  background: #ffffff;
  color: #0f172a;
  box-shadow: 0 24px 48px -12px rgb(15 23 42 / 0.22);
  max-inline-size: min(32rem, calc(100vw - 2rem));
  inline-size: 100%;
  overscroll-behavior: contain;
}

dialog.mwg-dossier-drawer[open] {
  margin: 0 0 0 auto;
  height: 100dvh;
  max-height: 100dvh;
  width: min(32rem, 100vw);
  border: 0;
  border-left: 1px solid #e2e8f0;
  border-radius: 1.25rem 0 0 1.25rem;
  background: #ffffff;
  display: flex;
  flex-direction: column;
  overscroll-behavior: contain;
}

.mwg-tethered-popover[popover] {
  border-radius: 1rem;
  border: 1px solid #e2e8f0;
  background-color: #ffffff;
  color: #0f172a;
  padding: 0.875rem;
  box-shadow: 0 20px 40px -12px rgb(15 23 42 / 0.18), 0 4px 12px -4px rgb(15 23 42 / 0.08);
}
@supports (position-area: block-end) {
  .mwg-tethered-popover[popover] {
    inset: auto;
    margin: 0.375rem 0 0 0;
    position-area: block-end span-inline-start;
    position-try-fallbacks: flip-block, flip-inline, flip-block flip-inline;
  }
}

/* ============================================================================
   5. Smooth <details>, Determinate <progress>, :switch, :user-invalid & Copy Tip
   ============================================================================ */
.mwg-accordion details {
  border: 1px solid #e2e8f0;
  border-radius: 0.875rem;
  background-color: #ffffff;
  overflow: clip;
}
.mwg-accordion summary {
  list-style: none;
  display: flex;
  align-items: center;
  gap: 0.625rem;
  padding: 0.75rem 1rem;
  cursor: pointer;
  background-color: #f8fafc;
}
.mwg-accordion summary::-webkit-details-marker { display: none; }
.mwg-accordion details::details-content { interpolate-size: allow-keywords; overflow: clip; }
.mwg-accordion details:not([open])::details-content { block-size: 0; }
@media (prefers-reduced-motion: no-preference) {
  .mwg-accordion details::details-content {
    transition: block-size 0.2s ease-in-out, content-visibility 0.2s ease-in-out, display 0.2s ease-in-out;
    transition-behavior: allow-discrete;
  }
}

progress.mwg-progress-bar {
  --bar-track: #e2e8f0;
  --bar-fill: #4f46e5;
  appearance: none;
  border: 0;
  overflow: clip;
  inline-size: 100%;
  block-size: 0.4375rem;
  border-radius: 9999px;
  background: var(--bar-track);
  display: block;
}
progress.mwg-progress-bar.is-emerald { --bar-fill: #059669; --bar-track: #d1fae5; }
progress.mwg-progress-bar.is-amber { --bar-fill: #d97706; }
progress.mwg-progress-bar.is-rose { --bar-fill: #e11d48; }
progress.mwg-progress-bar::-webkit-progress-bar { background: transparent; }
progress.mwg-progress-bar::-webkit-progress-value { background: var(--bar-fill); border-radius: 9999px; transition: inline-size 0.25s ease; }
progress.mwg-progress-bar::-moz-progress-bar { background: var(--bar-fill); border-radius: 9999px; transition: inline-size 0.25s ease; }

input[type="checkbox"].mwg-switch { accent-color: #4f46e5; cursor: pointer; }
@supports not selector(:switch) {
  input[type="checkbox"].mwg-switch {
    appearance: none;
    inline-size: 2.15rem;
    block-size: 1.2rem;
    border-radius: 9999px;
    background-color: #cbd5e1;
    border: 1px solid #94a3b8;
    position: relative;
    display: inline-flex;
    align-items: center;
    transition: background-color 0.15s ease;
  }
  input[type="checkbox"].mwg-switch::before {
    content: "";
    inline-size: 0.85rem;
    block-size: 0.85rem;
    border-radius: 9999px;
    background: #ffffff;
    transform: translateX(0.125rem);
    transition: transform 0.15s ease;
  }
  input[type="checkbox"].mwg-switch:checked { background-color: #4f46e5; border-color: #4338ca; }
  input[type="checkbox"].mwg-switch:checked::before { transform: translateX(1.02rem); }
}

.mwg-choice-card {
  border: 1.5px solid #e2e8f0;
  background-color: #ffffff;
  border-radius: 0.875rem;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.mwg-choice-card:has(> input:checked),
.mwg-choice-card[data-active="true"] {
  border-color: #4f46e5;
  box-shadow: 0 0 0 3px rgb(79 70 229 / 0.1);
}

.mwg-error-msg { display: none; color: #be123c; font-size: 0.78rem; font-weight: 600; margin-block-start: 0.25rem; }
:is(.mwg-validated-field:user-invalid, .mwg-validated-field.user-invalid-fallback) {
  border-color: #dc2626 !important;
  background-color: #fef2f2 !important;
}
:is(.mwg-validated-field:user-invalid, .mwg-validated-field.user-invalid-fallback) + .mwg-error-msg { display: block; }
.mwg-field-card:has(:user-invalid), .mwg-field-card.has-error-fallback {
  border-color: #d93025 !important;
  background-color: #fff8f8 !important;
}

.mwg-chat-textarea { field-sizing: content; height: auto; width: 100%; min-block-size: 1.5lh; max-block-size: 6lh; resize: none; }
.mwg-file-input::file-selector-button {
  margin-inline-end: 0.75rem; padding: 0.375rem 0.75rem; border-radius: 0.5rem;
  border: 1px solid #cbd5e1; background: #f8fafc; color: #334155; font-size: 0.75rem; font-weight: 600; cursor: pointer;
}
.mwg-file-input::file-selector-button:hover { background: #eef2ff; border-color: #a5b4fc; color: #3730a3; }

.visually-hidden:where(:not(:focus-within, :active)) {
  position: absolute !important; clip-path: inset(50%) !important; overflow: hidden !important;
  width: 1px !important; height: 1px !important; white-space: nowrap !important;
}
```

---

## 2. Reusable `ChartCard.tsx` Wrapper (Anti-Zero-Flash Standard)

```tsx
import React from 'react'

export function ChartCard({
  title,
  subtitle,
  loading,
  empty,
  emptyMessage = 'No data for this period',
  actions,
  children,
  className = '',
}: {
  title: string
  subtitle?: string
  loading?: boolean
  empty?: boolean
  emptyMessage?: string
  actions?: React.ReactNode
  children: React.ReactNode
  className?: string
}) {
  return (
    <div className={`bg-white border border-slate-200 rounded-2xl overflow-hidden ${className}`}>
      <div className="px-3 py-2.5 border-b border-slate-100 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-sm font-black text-slate-900 tracking-tight">{title}</h3>
          {subtitle && <p className="text-xs text-slate-500 font-medium mt-0.5">{subtitle}</p>}
        </div>
        {actions}
      </div>
      <div className="px-2 py-3 sm:px-3">
        {loading ? (
          <div className="h-48 rounded-xl bg-slate-100 animate-pulse" />
        ) : empty ? (
          <div className="h-48 flex items-center justify-center text-sm font-semibold text-slate-400">
            {emptyMessage}
          </div>
        ) : (
          children
        )}
      </div>
    </div>
  )
}
```

---

## 3. Canonical App Shell Skeleton (`Sidebar` + `Sticky Glass Topbar`)

```tsx
<div className="min-h-screen bg-slate-50 text-slate-900 flex">
  {/* Fixed Role Sidebar: w-80/w-20 for 3-tier Admin; w-64/w-16 for 2-tier User */}
  <aside
    className={`fixed inset-y-0 left-0 z-40 bg-white border-r border-slate-200 flex flex-col transition-all duration-300 ${
      collapsed ? 'w-20' : 'w-80'
    }`}
  >
    {/* Brand Header + Search + SortableSidebarList + Collapse Footer */}
  </aside>

  {/* Main Viewport */}
  <div className={`flex-1 flex flex-col min-w-0 w-full transition-all duration-300 ${collapsed ? 'lg:pl-20' : 'lg:pl-80'}`}>
    <header className="sticky top-0 z-30 h-16 bg-white/90 backdrop-blur-md border-b border-slate-200 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-3 shadow-sm min-w-0">
      <div className="flex items-center gap-2 text-sm text-slate-500 font-semibold truncate">
        <span className="text-slate-400">Portal</span>
        <span>/</span>
        <span className="text-indigo-600 font-bold truncate">{activeViewTitle}</span>
      </div>
      <div className="flex items-center gap-2.5 shrink-0">
        {/* ActiveCycleNavbarSwitcher + TenantSelector (SuperAdmin) + LanguageSwitcher + ProfileBadge */}
      </div>
    </header>

    <main className="flex-1 min-h-0 p-4 sm:p-6 lg:p-8 max-w-[1600px] w-full mx-auto">
      {children}
    </main>
  </div>
</div>
```
