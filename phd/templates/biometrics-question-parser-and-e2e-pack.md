# Template Pack G — Biometric WASM Math, `.docx`/`.pdf` Question Parser, Shodhganga Similarity & Playwright E2E Generators

Drop these exact algorithms, regex parsers, and test utilities into any new ERP needing client-side KYC/photo/signature verification, automated MCQ document ingestion, semantic title/proposal deduplication, or binary E2E test buffers.

---

## 1. MediaPipe 3D Head-Pose, Laplacian Sharpness, Passport Matting & Blue-Pen Signature Math

### A. 3D Euler Angles (`pitch`, `yaw`, `roll`) from MediaPipe `facialTransformationMatrixes`
```ts
// m is MediaPipe's 4x4 column-major matrix (Float32Array length 16)
export function computeHeadPoseDegrees(m: ArrayLike<number>) {
  const s0 = Math.hypot(m[0], m[1], m[2]) || 1
  const s1 = Math.hypot(m[4], m[5], m[6]) || 1
  const s2 = Math.hypot(m[8], m[9], m[10]) || 1
  const c01 = m[1] / s0
  const c11 = m[5] / s1
  const c20 = m[8] / s2, c21 = m[9] / s2, c22 = m[10] / s2

  const pitch = Math.asin(Math.max(-1, Math.min(1, -c21))) * (180 / Math.PI) // |pitch| <= 18°
  const yaw = Math.atan2(c20, c22) * (180 / Math.PI)                         // |yaw|   <= 15°
  const roll = Math.atan2(c01, c11) * (180 / Math.PI)                        // |roll|  <= 12°
  return { pitch, yaw, roll }
}
```

### B. 2D 4-Neighbor Laplacian Sharpness & BT.601 Exposure (`cropStats`)
```ts
// g is grayscale Float32Array of size S * S where g[i] = 0.299*R + 0.587*G + 0.114*B
export function computeLumaAndLaplacianVariance(g: Float32Array, S: number) {
  let lumaSum = 0
  for (let i = 0; i < g.length; i++) lumaSum += g[i]
  const meanLuma = lumaSum / g.length // require [45, 220]

  let sumL = 0, sumL2 = 0, count = 0
  for (let y = 1; y < S - 1; y++) {
    for (let x = 1; x < S - 1; x++) {
      const idx = y * S + x
      const L = 4 * g[idx] - g[idx - 1] - g[idx + 1] - g[idx - S] - g[idx + S]
      sumL += L
      sumL2 += L * L
      count++
    }
  }
  const meanL = sumL / Math.max(1, count)
  const sharpnessVar = sumL2 / Math.max(1, count) - meanL * meanL // require >= 25
  return { meanLuma, sharpnessVar }
}

// Hermite smoothstep feathering for 420x540 (3.5x4.5cm) AI Passport Background Studio
export function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)))
  return t * t * (3 - 2 * t)
}
```

### C. Blue-Pen-Safe Signature Validator (`400×180` Canvas)
```ts
export function analyzeSignatureCanvas(rgba: Uint8ClampedArray, w = 400, h = 180) {
  const total = w * h
  const lum = new Float32Array(total)
  let lightBg = 0, colorful = 0, ink = 0

  for (let i = 0; i < total; i++) {
    const r = rgba[i * 4], g = rgba[i * 4 + 1], b = rgba[i * 4 + 2]
    const y = 0.299 * r + 0.587 * g + 0.114 * b
    lum[i] = y
    const sat = Math.max(r, g, b) - Math.min(r, g, b)
    const isBluePenInk = b > r + 20 && b > g + 10 && y < 175
    if (y >= 155 && sat <= 55) lightBg++
    if (sat > 65 && !isBluePenInk) colorful++ // exempt blue ballpoint pen!
    if (y < 140 || isBluePenInk) ink++
  }

  let edgeTransitions = 0
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const idx = y * w + x
      if (Math.abs(lum[idx + 1] - lum[idx - 1]) > 45 || Math.abs(lum[idx + w] - lum[idx - w]) > 45) {
        edgeTransitions++
      }
    }
  }

  return {
    bgOk: lightBg / total >= 0.62 && colorful / total <= 0.18,
    inkDensityOk: ink / total >= 0.0025 && ink / total <= 0.28,
    sharpnessOk: ink > 15 && edgeTransitions / ink >= 0.12,
  }
}
```

---

## 2. Multi-Format Question Paper Parser, SHA-256 Stem Hash & Zero-Dep `.docx` Fallback

```python
import hashlib, io, re, zipfile
import xml.etree.ElementTree as ET


def compute_question_hash(question_text: str) -> str:
    """Devanagari-preserving normalized stem SHA-256 hash preventing duplicate MCQs."""
    norm = re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", (question_text or "").lower()).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def extract_docx_text_zero_dep(raw_bytes: bytes) -> str:
    """Zero-dependency OpenXML fallback when python-docx is unavailable."""
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    paras = ["".join(t.text or "" for t in p.findall(".//w:t", ns)).strip() for p in root.findall(".//w:p", ns)]
    return "\n".join(p for p in paras if p)


# Canonical MCQ Document Regex Grammar (document_question_parser.py)
MAX_MARKS_RE = re.compile(r"(?i)(?:Max(?:imum)?\s*Marks|Total\s*Marks|Marks)[\s\:\=]+(\d+)")
DURATION_RE = re.compile(r"(?i)(?:Time(?:\s*Allowed)?|Duration)[\s\:\=]+(\d+(?:\.\d+)?)\s*(mins?|minutes?|hours?|hrs?)?")
END_KEY_BLOCK_RE = re.compile(r"(?i)(?:Answer\s*Key|Answers?|Solutions?|Answer\s*Sheet)[\s\:\-]+([\s\S]+)$")
END_KEY_PAIR_RE = re.compile(r"(?:Q(?:uestion)?[\s\.]*)?(\d+)[\s\.\:\-\)\=]+(?:\(?([A-Da-d])\)?)")
QUESTION_SPLIT_RE = re.compile(r"(?:\n|^)(?:Q(?:uestion)?[\s\.\:\-]*(\d+)[\.\:\)]|\((\d+)\)|(\d+)[\.\)])\s+")
OPTION_SPLIT_RE = re.compile(r"(?:^|\n|\s{2,}|\t)(?:\(?([A-Da-d])[\.\)]|\b([A-Da-d])[\.\)])\s+")
INLINE_ANS_RE = re.compile(r"(?i)(?:\bAnswer\b|\bAns\b|\bCorrect\s*Option\b|\bKey\b)[\s\:\-\.]+(?:\(?([A-Da-d])\)?)")
```

---

## 3. Hybrid Shodhganga Title Similarity & INFLIBNET Sentence-Case Converter

```python
from difflib import SequenceMatcher
import re

PRESERVED_ACRONYMS = {
    "AI", "ML", "NLP", "IOT", "IIOT", "5G", "6G", "UGC", "DNA", "RNA",
    "PCR", "COVID", "HIV", "CRISPR", "FPGA", "VLSI", "GPU", "CPU", "SQL", "API", "HTTP", "PHD", "NEP",
}


def compute_hybrid_title_similarity(proposed: str, existing: str, stopwords: set[str]) -> float:
    """50% Salient-Token Jaccard + 50% Character SequenceMatcher (0..100 scale)."""
    clean_a = re.sub(r"[^\w\s]", " ", proposed.lower(), flags=re.UNICODE)
    clean_b = re.sub(r"[^\w\s]", " ", existing.lower(), flags=re.UNICODE)
    toks_a = {w for w in clean_a.split() if len(w) > 2 and w not in stopwords}
    toks_b = {w for w in clean_b.split() if len(w) > 2 and w not in stopwords}
    jaccard = (len(toks_a & toks_b) / len(toks_a | toks_b)) if (toks_a or toks_b) else 0.0
    seq_ratio = SequenceMatcher(None, " ".join(clean_a.split()), " ".join(clean_b.split())).ratio()
    return round((0.5 * jaccard + 0.5 * seq_ratio) * 100.0, 1)  # <25 ORIGINAL | 25..60 MODERATE | >60 HIGH_RISK


def to_inflibnet_sentence_case(title: str) -> str:
    """Preserves Devanagari titles intact; converts English titles while keeping technical acronyms uppercase."""
    if re.search(r"[\u0900-\u097F]", title or ""):
        return (title or "").strip()
    words = (title or "").strip().split()
    out = []
    for idx, w in enumerate(words):
        stripped = re.sub(r"^[^\w]+|[^\w]+$", "", w)
        if stripped.upper() in PRESERVED_ACRONYMS:
            out.append(w.replace(stripped, stripped.upper()))
        elif idx == 0:
            out.append(w[:1].upper() + w[1:].lower())
        else:
            out.append(w.lower())
    return " ".join(out)
```

---

## 4. Upload Magic-Byte / Malware Blocker & Playwright Binary Test Generators

```python
# Backend upload guard (rejects disguised Windows PE, Linux ELF, and EICAR test signatures)
FORBIDDEN_SIGNATURES = (b"MZ", b"\x7fELF", b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE")
MAGIC_HEADERS = {
    "pdf": (b"%PDF",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "docx": (b"PK\x03\x04",),
}
```

```ts
// Playwright E2E synthetic valid PDF/JPEG & disguised-MZ malware buffer generator (tests/utils/file-generator.ts)
import type { Page } from '@playwright/test'

export const TestAssets = {
  createPdfBuffer(sizeInMb = 0.1): Buffer {
    const header = Buffer.from('%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n')
    const footer = Buffer.from('\n%%EOF\n')
    const target = Math.max(header.length + footer.length, Math.floor(sizeInMb * 1024 * 1024))
    return Buffer.concat([header, Buffer.alloc(target - header.length - footer.length, 0x20), footer])
  },
  createDisguisedExecutable(): Buffer {
    return Buffer.concat([Buffer.from([0x4d, 0x5a, 0x90, 0x00]), Buffer.alloc(256, 0xcc)]) // MZ PE header
  },
}

export function attachErrorCollectors(page: Page, serverErrors: string[], pageErrors: string[]) {
  page.on('pageerror', (err) => pageErrors.push(err.message))
  page.on('response', (res) => {
    if (res.status() >= 500) serverErrors.push(`${res.status()} ${res.request().method()} ${res.url()}`)
  })
}
```
