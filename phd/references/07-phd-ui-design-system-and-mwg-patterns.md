# Reference 07 — PhD UI Design System & Modern Web Guidance (`mwg-*`) Component Architecture

> **Drop-In CSS & React Components:** Copy the complete production CSS & React shells from [Template Pack E — PhD UI & MWG Design System](./../templates/phd-ui-mwg-design-system-pack.md).

Whenever the user asks to **"use the PhD UI"**, **"match the PRPMS light-portal workbench style"**, or build clean enterprise dashboards, forms, and desks, apply every rule in this blueprint.

---

## 1. Visual Identity, Color Palette & Portal Accents

PRPMS uses a **high-clarity Light-Portal Workbench aesthetic** (never heavy dark-mode admin templates or low-contrast gray-on-gray text):

- **Canvas & Surface Elevation:**
  - Page background: `#f8fafc` (`bg-slate-50`)
  - Primary workbench sheet / card: `#ffffff` (`bg-white`) with `border: 1px solid #e2e8f0` (`border-slate-200`), `rounded-2xl` (`1rem–1.125rem`), and subtle ambient elevation (`box-shadow: 0 1px 2px rgb(15 23 42 / 0.03), 0 12px 32px -10px rgb(15 23 42 / 0.06)`).
  - Primary Ink: `#0f172a` (`text-slate-900`); Secondary Ink: `#475569` (`text-slate-600`); Muted Label: `#64748b` (`text-slate-500`).
- **Role-Based Portal Accent System (`App.tsx`):**
  - **All 3 Authenticated Sidebars Unified on Light Indigo & Slate:** Sidebar `1A` (Guide `w-64`/`w-16`, plus Dual-Role Staff+Guide inherited `"University Admin Desks"` group), Sidebar `1A-2` (Candidate/Scholar `w-64`/`w-16` with 4 progressive stage groups & `left: 72px` collapsed flyout), and Sidebar `1B` (Staff/Admin/Referee `w-80`/`w-20` 3-tier hierarchy with `left: 88px` flyout & `SortableSidebarList` Customize Mode) share crisp `#ffffff` surfaces and `bg-indigo-50/90 text-indigo-700` (`#4f46e5`) active indicators.
  - **Contextual Section & Route Accents:** Individual cards/routes use `indigo`, `emerald` (`#059669`), `violet` (`#7c3aed`), `amber` (`#d97706`), and `cyan`.
- **Semantic Status Pill Palette (`border` + soft `50` tint + `700/800` text):**
  - **Approved / Cash / Cleared / Complete:** `bg-emerald-50 text-emerald-700 border-emerald-200`
  - **Online / UPI / Card / Info:** `bg-sky-50 text-sky-700 border-sky-200`
  - **Pending / Cheque / DD / Caution:** `bg-amber-50 text-amber-800 border-amber-200`
  - **Executive / Admission / Statutory:** `bg-violet-50 text-violet-700 border-violet-200`
  - **Demand / Action Needed:** `bg-orange-50 text-orange-700 border-orange-200`
  - **Rejected / Hold / Overdue / High-Risk:** `bg-rose-50 text-rose-700 border-rose-200`

---

## 2. Typography, Rhythm & Micro-Text Floor

- **Root Scaling:** `html { font-size: 15.5px; -webkit-font-smoothing: antialiased; text-rendering: optimizeLegibility; overflow-x: clip; }`.
- **Font Stack:** `'Inter', 'Noto Sans Devanagari', system-ui, -apple-system, sans-serif` with `font-size-adjust: from-font` and `html:lang(mr) body { line-height: 1.65; }` so Indic *shirorekha* and *matras* never clip.
- **Legibility Floor:**
  - All `input`, `select`, `textarea`, and `table td` enforce `0.875rem` (`14px`).
  - All `table th` enforce `0.75rem` (`12px`), `font-weight: 700`, `letter-spacing: 0.04em` uppercase.
  - Micro-classes `.text-[9px]` / `.text-[10px]` are lifted globally in CSS to `0.75rem` (`12px`), and `.text-[11px]` to `0.8125rem` (`13px`).
- **Optical Text Wrapping:** Apply `text-wrap: balance` on all `h1, h2, h3, h4` headings and `text-wrap: pretty` on `p, li` descriptions to eliminate awkward single-word orphans.

---

## 3. Master Application Shell Geometry (`App.tsx`)

1. **Responsive Fixed Sidebar (`<aside>`):**
   - **Admin 3-Tier Sidebar:** Expanded `w-80` (`lg:pl-80` on main wrapper), Collapsed icon rail `w-20` (`lg:pl-20`).
   - **Guide / Student 2-Tier Sidebar:** Expanded `w-64` (`lg:pl-64`), Collapsed `w-16` (`lg:pl-16`).
   - **Navigation Behaviour:** Exclusive single-open accordions for parent sections and Tier-2 sub-groups in normal mode; hovering/clicking icons in collapsed rail mode opens **separated Tier-2 floating flyout cards**.
   - **Admin Drag-and-Drop Customization:** `SUPER_ADMIN` and `INSTITUTE_ADMIN` can pin views and drag-reorder sections, sub-groups, and leaf items with a fixed indigo ring + horizontal drop-line indicator (`--drop-marker-color: #4f46e5`, `Highlight` in `forced-colors: active`).
   - **Mobile Overlay:** `fixed inset-0 bg-slate-900/40 backdrop-blur-xs z-30 lg:hidden`.
2. **Sticky Glass Header (`<header>`):**
   - `sticky top-0 z-30 h-16 bg-white/90 backdrop-blur-md border-b border-slate-200 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-3 shadow-sm`.
   - Left: Mobile menu button + Breadcrumb (`Brand / Active Workbench Title` in `text-indigo-600 font-bold`).
   - Right: `ActiveCycleNavbarSwitcher`, Super Admin Tenant Selector, `LanguageSwitcher` (`EN | मराठी`), Notification bell, and `ProfileBadge`.
3. **Scrollable Main Content:** `flex-1 flex flex-col min-w-0 w-full` with `flex-1 min-h-0 overflow-y-auto` inside full-height split studios.

---

## 4. Ten Signature PhD Workbench & Modern Web Guidance (`mwg-*`) Patterns

### Pattern 1: Subgrid Executive Command Cards (`mwg-hub-desk-card` & `mwg-hub-cycle-card`)
- Uses CSS Subgrid (`grid-row: span 3; display: grid; grid-template-rows: subgrid;`) across a responsive `1 → 2 → 4` column grid (`mwg-hub-desk-grid`) so card titles, body metrics, and action buttons align on exact horizontal baselines regardless of text length.
- Urgent attention cards set `data-urgent="true"` (amber border + soft glow); active cycle cards set `data-selected="true"` (`#4f46e5` border + `3px` indigo ring + subtle top indigo-50 gradient wash).

### Pattern 2: Split-Studio Collapsible Left Rail (`mwg-fb-split` & `mwg-fee-masters-rail-btn`)
- Complex configuration screens (Form Builder, Fee Setup, Master Data) use a 2-pane studio: `grid-template-columns: 18rem minmax(0, 1fr)` on `lg:` that smoothly collapses to `3.5rem minmax(0, 1fr)` when `data-rail-collapsed="true"`.
- Active rail buttons (`aria-current="true"`) turn `#4338ca` on `#eef2ff` with a `3px` vertical left accent bar (`::before`).

### Pattern 3: Single-Row Scroll-Snap Underline Tabs (`mwg-ga-tablist` / `mwg-fb-tablist`)
- Never wrap tabs into ugly multi-line stacks! Use `display: flex; flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; scroll-snap-type: inline proximity;`.
- Active tab (`aria-selected="true"`) renders a `3px solid #4f46e5` bottom pill bar (`::after`), using `currentColor` so it remains visible in Windows High Contrast (`forced-colors`) mode.

### Pattern 4: `@container` Sticky-to-Stacked Responsive Data Tables (`mwg-table-wrapper`)
- Wrapper sets `container-type: inline-size; overflow: auto; max-block-size: min(620px, 76vh);`.
- **Wide Container:** Sticky header (`thead { position: sticky; inset-block-start: 0; z-index: 2; }`) + sticky primary entity column (`tbody th[scope="row"] { position: sticky; inset-inline-start: 0; z-index: 1; }`).
- **Narrow Container (`@container (width < 640px)`):** Automatically hides `thead` and converts each `<tr>` into a clean rounded card (`border-radius: 0.75rem–0.875rem`), injecting field labels via `td[data-col-label]::before { content: attr(data-col-label) ": "; }` (translated automatically by `WholeSiteTranslator`!).

### Pattern 5: CSS Anchor-Positioned Tethered Popovers (`[popover]` + `position-area`)
- Policy summaries, schedule settings, toggletips, and row action menus use the native HTML `popover` attribute with CSS Anchor Positioning (`position-area: block-end span-inline-start; position-try-fallbacks: flip-block, flip-inline;`) and smooth `@starting-style` discrete transitions—zero third-party positioning library bloat!

### Pattern 6: Native Top-Layer `<dialog>` Modals, Right Slide-Over Dossiers & Find-in-Page Tabs
- **Centered Modal (`dialog.mwg-master-modal` & `StudentProfileDrawer.tsx`):** `border-radius: 1.25rem`, `overscroll-behavior: contain`, `<dialog closedby="any">`, blurred slate backdrop (`rgb(15 23 42 / 0.45)` + `backdrop-filter: blur(2px)`); `StudentProfileDrawer` renders a centered `max-w-4xl` 5-tab scholar dossier modal (`Overview`, `Academic`, `Form Answers`, `Documents`, `Personal`).
- **Right Slide-Over Dossier (`dialog.mwg-ga-dossier[open]`):** `margin: 0 0 0 auto; height: 100dvh; width: min(32rem, 100vw); border-radius: 1.25rem 0 0 1.25rem;`—used in `AdminGuideAllocationPage` for inline candidate/guide inspections without leaving the table.
- **Browser Ctrl+F Auto-Tab Switching (`hidden="until-found"` + `beforematch`):** Inactive tab panels in multi-tab workspaces (`StudentGuideFeedbackPage`, `InstituteBankAccountsPanel`, `AccessControlPage`) use `hidden="until-found"` with an `onBeforeMatch` listener so browser Find-in-Page (`Ctrl+F`) automatically switches to the matching tab!
- **Forensic Log Stream Deduplication (`AdminAuditLogsPage`):** Collapses consecutive identical rapid-fire events into a `_burstCount` badge and renders `old -> new` JSON field diff tables.

### Pattern 7: Zero-JS Animated `<details>` Accordions (`::details-content`)
- Uses `interpolate-size: allow-keywords` on `details::details-content` for smooth height transitions (honoring `prefers-reduced-motion`) + SVG mask chevron rotation (`-90deg` → `0deg`, RTL-safe `:dir(rtl)`).

### Pattern 8: Native `:switch` Toggles, `:has()` Choice Cards & Auto-Growing Textareas
- Checkboxes styled as crisp indigo/emerald pill switches (`mwg-fb-switch` with `@supports not selector(:switch)` track fallback), `44px` touch-target checkboxes (`mwg-checkbox-hit-target`), radio/checkbox cards highlighted via `.mwg-fb-choice-card:has(> input:checked)`, styled `::file-selector-button` uploads, and `field-sizing: content` auto-growing chat inputs (`1.5lh` to `6lh`).

### Pattern 9: Deferred `:user-invalid` Validation & Accessible Copy Tooltips
- **Never style `:invalid`** (which highlights untouched required inputs red on page load). Style `:user-invalid` (plus `.user-invalid-fallback`) and parent `.mwg-field-card:has(:user-invalid)` (`#fff8f8` tint + `#d93025` border).
- **Copy Buttons (`mwg-copy-btn`):** `>= 24x24px` button swapping `icon-copy` → `icon-check` on `[data-copied]` with an `opacity`-toggled (never `display: none`) sibling `role="status"` tooltip bubble.

### Pattern 10: `ChartCard` Executive Analytics & Anti-Zero-Flash Skeletons
- Wrap every Recharts visualization (`MoneyBarChart`, `CollectedVsBalanceDonut`, `HeadPieChart`, `CapacityBarChart`, `AgingBarChart`, `RequestFunnelChart`) in `ChartCard.tsx`:
  - Header with `text-sm font-black text-slate-900` title, `text-slate-500` subtitle, and right-aligned range/view pills (`7D | 30D`, `Donut | Heads`).
  - Built-in `h-48 rounded-xl bg-slate-100 animate-pulse` loading skeleton and centered empty-state message when `loading || (isSuperAdmin && !instituteId)`.
