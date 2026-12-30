#!/usr/bin/env python3
"""Deterministic 1-Command OnFees Workspace Scaffolder.

Creates the standard full-stack directory layout, git/docker ignore files,
Tailwind CSS v4 Vite config, TypeScript configs, and (for kalpataru/hybrid)
bootstraps bundled DejaVu fonts, crests, and ONNX vision models.

Usage:
    python ~/.gemini/config/skills/onfees/scripts/onfees-scaffold.py <target_dir> --track phd|kalpataru|payments|hybrid --name my-portal
"""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

GITIGNORE = """# Python
__pycache__/
*.py[cod]
.venv/
venv/
.pytest_cache/

# Node / Vite / Playwright
node_modules/
dist/
playwright-report/
test-results/

# Secrets & local state
.env
backend/.env
*.log
"""

DOCKERIGNORE_BACKEND = """__pycache__
*.pyc
.venv
venv
.pytest_cache
tests
.env
"""

DOCKERIGNORE_FRONTEND = """node_modules
dist
playwright-report
test-results
.env
"""

VITE_CONFIG_TS = """import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    target: 'es2022',
    sourcemap: false,
    assetsInlineLimit: 0,
  },
});
"""

TSCONFIG_JSON = """{
  "compilerOptions": {
    "target": "ES2022",
    "useDefineForClassFields": true,
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "isolatedModules": true,
    "moduleDetection": "force",
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true
  },
  "include": ["src"]
}
"""


def write_if_missing(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(content, encoding="utf-8")
        print(f"[scaffold] Created {path}")


def scaffold(target: Path, track: str, name: str, monogram: str) -> None:
    dirs = [
        "backend/alembic/versions",
        "backend/app/models",
        "backend/app/schemas",
        "backend/app/routers",
        "backend/app/services",
        "backend/app/scripts",
        "backend/app/assets/fonts",
        "backend/tests",
        "frontend/src/components",
        "frontend/src/lib",
        "frontend/src/pages/admin",
        "frontend/e2e",
    ]
    if track in ("kalpataru", "payments", "hybrid"):
        dirs.extend([
            "backend/app/payment_engine/gateways",
        ])
    if track in ("kalpataru", "hybrid"):
        dirs.append("backend/app/assets/models")
    if track in ("phd", "hybrid"):
        dirs.extend([
            "backend/app/core",
            "frontend/src/i18n",
            "frontend/src/context",
            "frontend/public/mediapipe",
        ])

    for d in dirs:
        (target / d).mkdir(parents=True, exist_ok=True)

    for pkg in ("backend/app", "backend/app/models", "backend/app/schemas", "backend/app/routers", "backend/app/services"):
        write_if_missing(target / pkg / "__init__.py", "")
    if track in ("kalpataru", "payments", "hybrid"):
        write_if_missing(target / "backend/app/payment_engine/__init__.py", "")
        write_if_missing(target / "backend/app/payment_engine/gateways/__init__.py", "")
    if track in ("phd", "hybrid"):
        write_if_missing(target / "backend/app/core/__init__.py", "")

    write_if_missing(target / ".gitignore", GITIGNORE)
    write_if_missing(target / "backend/.dockerignore", DOCKERIGNORE_BACKEND)
    write_if_missing(target / "frontend/.dockerignore", DOCKERIGNORE_FRONTEND)
    write_if_missing(target / "frontend/vite.config.ts", VITE_CONFIG_TS)
    write_if_missing(target / "frontend/tsconfig.json", TSCONFIG_JSON)

    if track in ("kalpataru", "hybrid"):
        skill_root = Path(__file__).resolve().parent.parent
        bootstrap_script = skill_root / "kalpataru" / "scripts" / "bootstrap-assets.py"
        if bootstrap_script.exists():
            subprocess.run(
                [
                    sys.executable,
                    str(bootstrap_script),
                    "--target",
                    str(target / "backend/app/assets"),
                    "--monogram",
                    monogram[:4].upper(),
                    "--subtitle",
                    name[:10].upper(),
                ],
                check=False,
            )

    print(f"[scaffold] Ready: {target} (track={track}, name={name})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scaffold a clean OnFees full-stack workspace.")
    parser.add_argument("target_dir", type=Path)
    parser.add_argument("--track", choices=("phd", "kalpataru", "payments", "hybrid"), required=True)
    parser.add_argument("--name", default="onfees-app")
    parser.add_argument("--monogram", default="ONF")
    args = parser.parse_args()
    scaffold(args.target_dir.resolve(), args.track, args.name, args.monogram)
