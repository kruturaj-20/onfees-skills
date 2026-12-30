#!/usr/bin/env python3
"""Deterministic OnFees Production Gate Auditor (18 Automated Gates).

Synthesizes Hallmark's sloplint, Supabase Postgres/RLS checks, Stripe/Easebuzz
webhook & callback timing-safety rules, and OnFees PhD + Kalpataru + Payments
production postmortems.

Usage:
    python ~/.gemini/config/skills/onfees/scripts/onfees-audit.py <project_dir> --track auto|phd|kalpataru|payments|hybrid
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import sys

SKIP_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    "playwright-report",
    "test-results",
}


@dataclass(frozen=True)
class Finding:
    severity: str  # "FAIL" | "WARN"
    gate: str
    location: str
    message: str


def iter_files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    out: list[Path] = []
    if not root.exists():
        return out
    for p in root.rglob("*"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file() and p.suffix.lower() in suffixes:
            out.append(p)
    return sorted(out)


def rel(p: Path, root: Path) -> str:
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return str(p)


def audit_project(root: Path, track: str) -> list[Finding]:
    findings: list[Finding] = []
    py_files = [
        p for p in iter_files(root, (".py",))
        if "tests/" not in rel(p, root) and not rel(p, root).startswith("tests/")
    ]
    ts_files = [
        p for p in iter_files(root, (".ts", ".tsx", ".js", ".jsx"))
        if "e2e/" not in rel(p, root) and ".spec." not in p.name and ".test." not in p.name
    ]
    css_files = iter_files(root, (".css",))
    sql_and_py = py_files + iter_files(root, (".sql",))

    if track == "auto":
        all_py_names = {p.name for p in py_files}
        track = "phd" if ("rls.py" in all_py_names or "permission_registry.py" in all_py_names) else "kalpataru"

    # Gate 1: Zero SQLAlchemy Float columns or float arithmetic on money in models/engines
    float_col_re = re.compile(
        r"(?:fee|amount|paise|rupee|gst|price|total|payable|balance)\w*\s*[:=][^\n]*\bFloat\b",
        re.IGNORECASE,
    )
    float_math_re = re.compile(
        r"\bfloat\s*\([^)\n]*(?:fee|amount|paise|rupee|gst|price|total|payable|balance)[^)\n]*\)\s*[*/+-]",
        re.IGNORECASE,
    )
    for p in py_files:
        rp = rel(p, root)
        if any(k in rp for k in ("models", "payment", "fee", "split", "ledger", "checkout", "finance")):
            text = p.read_text(encoding="utf-8", errors="ignore")
            for idx, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                if float_col_re.search(line) or float_math_re.search(line):
                    findings.append(Finding(
                        "FAIL", "G01-NO-FLOAT-MONEY", f"{rp}:{idx}",
                        "SQLAlchemy Float column or float arithmetic on money; use integer paise or Decimal/Numeric.",
                    ))

    # Gate 2..5 & 15: CSS & Tailwind v4 cleanliness (Hallmark + OnFees UI rules)
    uses_tw_v4 = False
    for p in css_files:
        rp = rel(p, root)
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if '@import "tailwindcss"' in txt or "@import 'tailwindcss'" in txt or "@theme" in txt:
            uses_tw_v4 = True
        for idx, line in enumerate(txt.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("/*") or stripped.startswith("*"):
                continue
            if ":invalid" in line and ":user-invalid" not in line:
                findings.append(Finding(
                    "FAIL", "G03-USER-INVALID-ONLY", f"{rp}:{idx}",
                    "Bare ':invalid' highlights untouched required inputs on page load; use ':user-invalid'.",
                ))
            if re.search(r"transition\s*:\s*all\b", line):
                findings.append(Finding(
                    "WARN", "G04-NO-TRANSITION-ALL", f"{rp}:{idx}",
                    "Avoid 'transition: all'; transition explicit properties only.",
                ))
            if re.search(r"(?:html|body)[^{]*\{[^}]*overflow-x\s*:\s*hidden", line):
                findings.append(Finding(
                    "WARN", "G15-OVERFLOW-X-CLIP", f"{rp}:{idx}",
                    "'overflow-x: hidden' on html/body breaks 'position: sticky' headers & rails; use 'overflow-x: clip'.",
                ))

    if uses_tw_v4:
        for legacy in ("tailwind.config.js", "tailwind.config.ts", "frontend/tailwind.config.js", "frontend/tailwind.config.ts"):
            if (root / legacy).exists():
                findings.append(Finding(
                    "FAIL", "G02-TAILWIND-V4-CLEAN", legacy,
                    "Legacy tailwind.config.* present alongside Tailwind v4 '@theme'; use '@tailwindcss/vite' only.",
                ))

    # Gate 5: ReportLab ₹ symbol with Type-1 Helvetica (renders black tofu square)
    for p in py_files:
        rp = rel(p, root)
        if "pdf" in rp or "export" in rp or "receipt" in rp:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if "₹" in txt and re.search(r'setFont\(\s*["\']Helvetica', txt):
                findings.append(Finding(
                    "FAIL", "G05-PDF-RUPEE-FONT", rp,
                    "Type-1 'Helvetica' lacks U+20B9 ('₹'); register bundled DejaVuSans or NotoSans TTF.",
                ))

    # Gate 6 & 7: Zero placeholder stubs / TODOs / blocking window.alert()
    stub_re = re.compile(r"\b(?:NotImplementedError|TODO:\s*implement|FIXME:)\b")
    for p in py_files:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for idx, line in enumerate(txt.splitlines(), 1):
            if stub_re.search(line):
                findings.append(Finding(
                    "FAIL", "G06-NO-STUBS", f"{rel(p, root)}:{idx}",
                    "Unfinished stub/TODO left in backend source.",
                ))
    alert_re = re.compile(r"\bwindow\.alert\s*\(|\balert\s*\(")
    for p in ts_files:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for idx, line in enumerate(txt.splitlines(), 1):
            if alert_re.search(line) and not line.lstrip().startswith("//"):
                findings.append(Finding(
                    "WARN", "G07-NO-WINDOW-ALERT", f"{rel(p, root)}:{idx}",
                    "Use inline StatusBanner or accessible <dialog> instead of blocking browser alert().",
                ))

    # Gate 8: CSV formula-injection & UTF-8 BOM check
    for p in [f for f in py_files if "csv" in f.name.lower()]:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if "\\ufeff" not in txt and "\ufeff" not in txt:
            findings.append(Finding(
                "WARN", "G08-CSV-UTF8-BOM", rel(p, root),
                "Prepend UTF-8 BOM ('\\ufeff') on CSV exports so Windows Excel renders ₹ and Indic names cleanly.",
            ))

    # Gate 13: Async SQLAlchemy implicit lazy="subquery" warning
    for p in [f for f in py_files if "models/" in rel(f, root)]:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for idx, line in enumerate(txt.splitlines(), 1):
            if re.search(r'relationship\([^)]*lazy\s*=\s*["\']subquery["\']', line):
                findings.append(Finding(
                    "WARN", "G13-ASYNC-SELECTINLOAD", f"{rel(p, root)}:{idx}",
                    "Prefer explicit 'selectinload()' in AsyncSession queries over model-level lazy='subquery'.",
                ))

    # Gate 14: Webhook / callback signature non-constant-time comparison check (Stripe/Easebuzz standard)
    insecure_sig_re = re.compile(r"\b(?:expected_hash|computed_hash|expected_sig|webhook_sig)\s*(?:==|!=)\s*\w+")
    for p in py_files:
        rp = rel(p, root)
        if any(k in rp for k in ("webhook", "easebuzz", "razorpay", "security", "payment")):
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for idx, line in enumerate(txt.splitlines(), 1):
                if not line.lstrip().startswith("#") and insecure_sig_re.search(line):
                    findings.append(Finding(
                        "FAIL", "G14-CONSTANT-TIME-DIGEST", f"{rp}:{idx}",
                        "Compare cryptographic signatures/hashes exclusively with hmac.compare_digest().",
                    ))

    # Gate 16..18: Payment Gateway Redirect Allowlist, SURL Hash Verification & Mock Route Guard
    if track in ("kalpataru", "payments", "hybrid"):
        # G16: Easebuzz hosted checkout redirect helper must enforce host prefix allowlist
        for p in ts_files:
            rp = rel(p, root)
            if "easebuzz" in rp.lower():
                txt = p.read_text(encoding="utf-8", errors="ignore")
                if "window.location" in txt and "startsWith(" not in txt and "ALLOWED_" not in txt:
                    findings.append(Finding(
                        "FAIL", "G16-EASEBUZZ-REDIRECT-ALLOWLIST", rp,
                        "Easebuzz hosted redirect must validate URL against pay.easebuzz.in/pay/ & testpay.easebuzz.in/pay/ allowlist before navigating.",
                    ))

        # G17: Dedicated Easebuzz SURL callback handler must verify reverse hash (not blindly confirm)
        for p in py_files:
            rp = rel(p, root)
            if "routers/" in rp and ("checkout" in rp or "payment" in rp):
                txt = p.read_text(encoding="utf-8", errors="ignore")
                if "/callback/easebuzz/success" in txt:
                    if not any(tok in txt for tok in ("verify_easebuzz_reverse_hash", "process_easebuzz_callback_or_webhook", "process_single_easebuzz_callback_or_webhook", "process_verified_easebuzz_event")):
                        findings.append(Finding(
                            "FAIL", "G17-NO-SURL-ROUTE-TRUST", rp,
                            "SURL callback route must invoke cryptographic reverse-hash + S2S retrieve verification; never trust URL path alone.",
                        ))

        # G18: Mock payment helper routes must guard against live mode (404 when not mock)
        mock_route_re = re.compile(r'@router\.post\(\s*["\'][^"\']*(?:mock-sign|mock-fail|mock-pending|simulate-mock)[^"\']*["\']')
        for p in py_files:
            rp = rel(p, root)
            if "routers/" in rp:
                txt = p.read_text(encoding="utf-8", errors="ignore")
                if mock_route_re.search(txt):
                    if 'payment_mode != "mock"' not in txt and "payment_mode != 'mock'" not in txt:
                        findings.append(Finding(
                            "FAIL", "G18-MOCK-PROD-GUARD", rp,
                            "Mock payment/webhook simulator routes must verify runtime payment_mode == 'mock' and raise 404 in live mode.",
                        ))

    # Gate 9, 10, 12: Multi-tenant PostgreSQL RLS & Supabase View Security Invoker checks
    if track in ("phd", "hybrid"):
        for p in sql_and_py:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if "ENABLE ROW LEVEL SECURITY" in txt and "FORCE ROW LEVEL SECURITY" not in txt:
                findings.append(Finding(
                    "FAIL", "G09-FORCE-RLS", rel(p, root),
                    "ENABLE ROW LEVEL SECURITY without FORCE ROW LEVEL SECURITY lets table owner bypass tenant isolation.",
                ))
            if "migrations" not in p.name and re.search(r"set_config\(\s*['\"]app\.[^)]*,\s*false\s*\)", txt, re.IGNORECASE):
                findings.append(Finding(
                    "FAIL", "G10-RLS-GUC-LOCAL", rel(p, root),
                    "set_config('app.*', ..., false) leaks tenant GUCs across pooled asyncpg connections; pass 'true'.",
                ))
            for m in re.finditer(r"CREATE\s+(?:OR\s+REPLACE\s+)?VIEW\s+([^\s(]+)(.{0,120})", txt, re.IGNORECASE | re.DOTALL):
                if "security_invoker" not in m.group(2).lower():
                    findings.append(Finding(
                        "FAIL", "G12-VIEW-SECURITY-INVOKER", rel(p, root),
                        f"SQL VIEW '{m.group(1)}' lacks 'WITH (security_invoker = true)' and will bypass RLS as owner.",
                    ))

    # Gate 11: Kalpataru HttpOnly cookie admin auth check
    if track == "kalpataru":
        for p in ts_files:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"localStorage\.(?:setItem|getItem)\s*\(\s*['\"][^'\"]*(?:token|jwt|admin)", txt, re.IGNORECASE):
                findings.append(Finding(
                    "FAIL", "G11-HTTPONLY-ADMIN-AUTH", rel(p, root),
                    "Kalpataru track forbids storing admin JWTs in localStorage; use HttpOnly SameSite=Strict cookies + X-CSRF-Token.",
                ))

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Run OnFees 18-gate production quality & architecture auditor.")
    parser.add_argument("project_dir", type=Path, help="Path to target project root")
    parser.add_argument("--track", choices=("auto", "phd", "kalpataru", "payments", "hybrid"), default="auto")
    args = parser.parse_args()

    root = args.project_dir.resolve()
    if not root.exists():
        print(f"ERROR: Project directory not found: {root}", file=sys.stderr)
        return 2

    findings = audit_project(root, args.track)
    fails = [f for f in findings if f.severity == "FAIL"]
    warns = [f for f in findings if f.severity == "WARN"]

    print(f"OnFees Audit · root={root.name} · track={args.track} · {len(fails)} FAIL · {len(warns)} WARN")
    for f in findings:
        print(f"  [{f.severity}] {f.gate} @ {f.location} — {f.message}")

    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
