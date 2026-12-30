# Template Pack C — Frontend Core, React-Safe `WholeSiteTranslator`, Utilities & Tailwind v4 Design System

Drop these self-contained TypeScript/CSS modules into `frontend/src/` when scaffolding a new React 19 + Vite + Tailwind CSS v4 ERP.

---

## 1. `src/lib/api.ts` (Dev vs Nginx Relative Proxy Routing)

```ts
// Treat empty string "" in .env as unset so dev hits localhost:8000 while beta/prod route via same-origin Nginx
const rawApiUrl = (import.meta.env.VITE_API_URL as string | undefined)?.trim()
const API_BASE = rawApiUrl || (import.meta.env.DEV ? 'http://localhost:8000' : '')
export default API_BASE
```

---

## 2. `src/lib/numericInput.ts`, `textCapitalize.ts` & `chartFormat.ts`

```ts
// src/lib/numericInput.ts
export function sanitizeNumericInput(raw: string, allowDecimal = true): string {
  if (raw == null) return ''
  let cleaned = ''
  let seenDot = false
  for (const ch of String(raw)) {
    if (ch >= '0' && ch <= '9') cleaned += ch
    else if (allowDecimal && ch === '.' && !seenDot) {
      cleaned += '.'
      seenDot = true
    }
  }
  if (!cleaned) return ''
  if (cleaned.startsWith('.')) cleaned = `0${cleaned}`
  return cleaned.replace(/^0+(?=\d)/, '') // "0434" -> "434", preserves "0" & "0.5"
}

/** Prevents FastAPI 422 Pydantic validation arrays from rendering as "[object Object]". */
export function formatApiErrorDetail(errData: any, fallback = 'Operation failed'): string {
  if (!errData) return fallback
  const detail = errData.detail ?? errData.message ?? errData.error
  if (!detail) return fallback
  if (typeof detail === 'string') return detail.trim() || fallback
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((item) => {
        if (!item) return ''
        if (typeof item === 'string') return item
        const loc = Array.isArray(item.loc) ? item.loc.filter((p: any) => !['body', 'query', 'path'].includes(p)) : []
        return `${loc.length ? `${loc.join('.')}: ` : ''}${item.msg || item.message || JSON.stringify(item)}`
      })
      .filter(Boolean)
    return msgs.join('; ') || fallback
  }
  return typeof detail === 'object' ? detail.message || JSON.stringify(detail) : String(detail) || fallback
}
```

```ts
// src/lib/textCapitalize.ts — Leaves leading digits like "10th" untouched ("10th", never "10Th")
export function capitalizeFirstAlphabet(value: string): string {
  if (!value) return value
  return value.replace(/^(\s*)(\p{L})/u, (_, ws: string, ch: string) => `${ws}${ch.toUpperCase()}`)
}
```

```ts
// src/lib/chartFormat.ts — Indian Rupee Lakh/Crore formatters
export function inr(n: number, fractionDigits = 0): string {
  return Number(n || 0).toLocaleString('en-IN', {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  })
}

export function inrShort(n: number): string {
  const v = Number(n || 0)
  if (Math.abs(v) >= 1_00_00_000) return `₹${(v / 1_00_00_000).toFixed(1)}Cr`
  if (Math.abs(v) >= 1_00_000) return `₹${(v / 1_00_000).toFixed(1)}L`
  if (Math.abs(v) >= 1_000) return `₹${(v / 1_000).toFixed(1)}k`
  return `₹${inr(v)}`
}
```

---

## 3. `src/i18n/WholeSiteTranslator.tsx` (Zero-DOM-Wrap Bilingual Engine)

Translates the entire React app into a secondary language (`mr`, `hi`, `gu`, `ta`, etc.) by mutating `Text.data` and attributes in-place using `WeakMap` + `MutationObserver`—avoiding all React `removeChild` VDOM crashes and restoring 100% original English on toggle:

```tsx
import React, { useEffect } from 'react'

const TRANSLATABLE_ATTRS = ['placeholder', 'title', 'aria-label', 'data-col-label'] as const
type TranslatableAttr = (typeof TRANSLATABLE_ATTRS)[number]
const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'CODE', 'PRE', 'SVG', 'PATH', 'TEXTAREA', 'INPUT'])

function shouldSkip(el: Element | null): boolean {
  if (!el || SKIP_TAGS.has(el.tagName)) return true
  if (el.tagName === 'OPTION' && !el.hasAttribute('value')) return true // preserve select.value!
  if (el.closest('[data-no-translate="true"], [translate="no"], .font-mono, code, pre, svg')) return true
  const langAnc = el.closest('[lang="en"], [lang="mr"]')
  if (langAnc && langAnc !== document.documentElement) return true
  return false
}

export const WholeSiteTranslator: React.FC<{
  language: 'en' | 'mr'
  disableTranslation?: boolean
  translateFn: (enText: string) => string | null | undefined
}> = ({ language, disableTranslation = false, translateFn }) => {
  useEffect(() => {
    const root = document.body
    if (!root) return
    const win = window as any
    win.__erpTextMap ??= new WeakMap<Text, { en: string; mr: string }>()
    win.__erpTextSet ??= new Set<WeakRef<Text>>()
    win.__erpAttrMap ??= new WeakMap<HTMLElement, Partial<Record<TranslatableAttr, { en: string; mr: string }>>>()
    win.__erpAttrSet ??= new Set<WeakRef<HTMLElement>>()

    let selfMutating = false

    const restoreEnglish = () => {
      selfMutating = true
      try {
        for (const ref of Array.from(win.__erpTextSet as Set<WeakRef<Text>>)) {
          const node = ref.deref()
          if (!node?.isConnected) { win.__erpTextSet.delete(ref); continue }
          const rec = win.__erpTextMap.get(node)
          if (rec && node.data === rec.mr) node.data = rec.en
        }
        for (const ref of Array.from(win.__erpAttrSet as Set<WeakRef<HTMLElement>>)) {
          const el = ref.deref()
          if (!el?.isConnected) { win.__erpAttrSet.delete(ref); continue }
          const rec = win.__erpAttrMap.get(el)
          if (!rec) continue
          for (const attr of TRANSLATABLE_ATTRS) {
            if (rec[attr] && el.getAttribute(attr) === rec[attr].mr) el.setAttribute(attr, rec[attr].en)
          }
        }
      } finally { selfMutating = false }
    }

    if (language !== 'mr' || disableTranslation) {
      restoreEnglish()
      return
    }

    const walk = (rootNode: Node) => {
      selfMutating = true
      try {
        const walker = document.createTreeWalker(rootNode, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT)
        let curr: Node | null = rootNode
        while (curr) {
          if (curr.nodeType === Node.TEXT_NODE) {
            const t = curr as Text
            if (!shouldSkip(t.parentElement) && t.data?.trim()) {
              const existing = win.__erpTextMap.get(t)
              const sourceEn = existing && t.data === existing.mr ? existing.en : t.data
              const mr = translateFn(sourceEn)
              if (mr && mr !== sourceEn) {
                win.__erpTextMap.set(t, { en: sourceEn, mr })
                win.__erpTextSet.add(new WeakRef(t))
                if (t.data !== mr) t.data = mr
              }
            }
          } else if (curr.nodeType === Node.ELEMENT_NODE) {
            const el = curr as HTMLElement
            if (!shouldSkip(el)) {
              for (const attr of TRANSLATABLE_ATTRS) {
                const val = el.getAttribute(attr)
                if (!val?.trim()) continue
                const rec = win.__erpAttrMap.get(el) || {}
                const sourceEn = rec[attr] && val === rec[attr]!.mr ? rec[attr]!.en : val
                const mr = translateFn(sourceEn)
                if (mr && mr !== sourceEn) {
                  rec[attr] = { en: sourceEn, mr }
                  win.__erpAttrMap.set(el, rec)
                  win.__erpAttrSet.add(new WeakRef(el))
                  if (val !== mr) el.setAttribute(attr, mr)
                }
              }
            }
          }
          curr = walker.nextNode()
        }
      } finally { selfMutating = false }
    }

    walk(root)
    const pendingNodes = new Set<Node>()
    let rafId = 0
    const flushPending = () => {
      rafId = 0
      const batch = Array.from(pendingNodes)
      pendingNodes.clear()
      for (const n of batch) if (n.isConnected) walk(n)
    }
    const scheduleWalk = (n: Node) => {
      pendingNodes.add(n)
      if (!rafId) rafId = requestAnimationFrame(flushPending)
    }

    const obs = new MutationObserver((mutations) => {
      if (selfMutating) return
      for (const m of mutations) {
        if (m.type === 'characterData' && m.target) scheduleWalk(m.target)
        else if (m.type === 'attributes' && m.target) scheduleWalk(m.target)
        else m.addedNodes.forEach((n) => scheduleWalk(n))
      }
    })
    obs.observe(root, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: [...TRANSLATABLE_ATTRS] })

    const onOverridesUpdated = () => walk(root)
    window.addEventListener('prpms:marathi-overrides-updated', onOverridesUpdated)
    return () => {
      obs.disconnect()
      if (rafId) cancelAnimationFrame(rafId)
      window.removeEventListener('prpms:marathi-overrides-updated', onOverridesUpdated)
    }
  }, [language, disableTranslation, translateFn])

  return null
}
```

### 5-Stage Deterministic `translateUiTextToMarathi` Grammar Pipeline (`wholeSiteMarathiDictionary.ts`)
1. **PII / Code / ID Guards:** Skip strings `>260` chars, pure Devanagari without `[A-Za-z]`, pure numbers/currency (`/^[₹$€£+\-0-9.,:%/()•·\s—–-]+$/`), emails/URLs (`@`, `http`, `/api/`), system IDs (`/^(PRN|CAND|TXN|INV|ORD|REC)[-_0-9]/i`), and uppercase enum codes (`/^[A-Z0-9_]{3,}$/`). Format Marathi dates/INR with BCP-47 **`mr-IN-u-nu-latn`** so digits stay `0-9`.
2. **Runtime DB Overrides → Exact → Case-Insensitive Lookup:** Check `RUNTIME_PHRASE_OVERRIDES` (pushed via `CustomEvent('prpms:marathi-overrides-updated')`) → `EXACT_MAP` → `LOWER_MAP` while preserving outer whitespace.
3. **Decorator Stripper & Re-Wrapper:** Strip & re-attach leading numbering (`1. `), bullets (`•`, `✓`, `⚠`), colons, and translate suffixes `(Optional)` → `(ऐच्छिक)`, `(Required)` → `(आवश्यक)`, `(Mandatory)` → `(अनिवार्य)`.
4. **Dynamic Count Regexes & English SVO → Marathi SOV Verb Inversion:** Match `Pending (12)` → `प्रलंबित (12)`, `Step X of Y` → `टप्पा X / Y`, and invert `Download/Upload/Approve/Reject/Add/Edit/View <Object>` by translating `<Object>` first (`Download Hall Ticket` → `प्रवेशपत्र डाउनलोड करा`).
5. **100%-Known-Word Compound Synthesizer (`PHRASE_GLOSSARY`):** Only synthesize multi-word labels word-by-word when **100% of tokens exist in `PHRASE_GLOSSARY`** so human names, cities, and research titles are never mangled!

---

## 4. `src/index.css` (Tailwind CSS v4 Enterprise Light-Portal Base)

```css
@import "tailwindcss";

@layer base {
  html {
    font-size: 15.5px;
    -webkit-font-smoothing: antialiased;
    text-rendering: optimizeLegibility;
    overflow-x: clip;
  }

  body {
    background-color: #f8fafc;
    color: #0f172a;
    font-family: 'Inter', 'Noto Sans Devanagari', system-ui, -apple-system, sans-serif;
    font-size-adjust: from-font;
    line-height: 1.5;
  }

  /* Prevent clipping of Devanagari/Indic shirorekha & matras */
  html:lang(mr) body {
    line-height: 1.65;
  }

  input:not([type="checkbox"]):not([type="radio"]):not([type="color"]):not([type="range"]),
  select,
  textarea,
  table td {
    font-size: 0.875rem !important; /* 14px */
    line-height: 1.4;
  }

  table th {
    font-size: 0.75rem; /* 12px */
    font-weight: 700;
    letter-spacing: 0.04em;
  }

  dialog:modal { overscroll-behavior: contain; }
  dialog::backdrop {
    background-color: rgb(15 23 42 / 0.55);
    backdrop-filter: blur(4px);
  }

  /* Forced-colors-safe accessible underline tab strip */
  .mwg-tab-btn { position: relative; flex: none; }
  .mwg-tab-btn[aria-selected="true"]::after {
    content: "";
    position: absolute;
    inset: auto 0 0;
    border-block-end: 3px solid currentColor;
  }
}
```
