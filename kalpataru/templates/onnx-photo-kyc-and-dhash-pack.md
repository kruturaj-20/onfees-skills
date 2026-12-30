# Template Pack 3 — Offline 3-Model ONNX Photo KYC, Dual 64-Bit `dHash` & React Uploader

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Reference:** [03-offline-onnx-photo-kyc-dhash-and-child-id.md](../references/03-offline-onnx-photo-kyc-dhash-and-child-id.md)

Drop-in 100% offline CPU photo KYC pipeline (`YuNet` solo-face/pose + `FairFace FP16` age/gender + `SigLIP Q8` AI-avatar check + `SHA-256` & 64-bit full/face `dHash`) plus EXIF-preserving client compression.

---

## 1. `backend/app/services/photo_validation.py` — Offline ONNX KYC & Dual `dHash`

```python
from dataclasses import dataclass, field
import hashlib, io, math, threading
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 25_000_000
MAX_RAW_BYTES = 8 * 1024 * 1024
_AI_META_MARKERS = (b"midjourney", b"dall-e", b"stable diffusion", b"comfyui", b"firefly", b"c2pa.actions", b"chatgpt")
_ARC_REF_5PTS_224 = np.array(
    [[76.59, 103.39], [147.41, 103.00], [112.05, 143.47], [83.00, 184.73], [141.55, 184.41]], dtype=np.float32
)
_AGE_MIDPOINTS = np.array([1.0, 6.0, 14.5, 24.5, 34.5, 44.5, 54.5, 64.5, 75.0], dtype=np.float32)

_MODEL_LOCK = threading.Lock()
_YUNET = None
_FAIRFACE = None
_SIGLIP = None


@dataclass
class CheckItem:
    code: str
    passed: bool
    message: str


@dataclass
class PhotoAnalysis:
    passed: bool
    normalized_jpeg: bytes
    sha256_hash: str
    dhash_64: int
    face_dhash_64: int | None
    quality_metrics: dict
    policy_flags: list[str] = field(default_factory=list)
    checks: list[CheckItem] = field(default_factory=list)


def detect_magic_mime(raw: bytes) -> str | None:
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def compute_dhash_64(pil_img: Image.Image) -> int:
    """64-bit horizontal gradient perceptual hash (stored as signed 64-bit int for PostgreSQL BIGINT)."""
    gray = np.asarray(pil_img.convert("L").resize((9, 8), Image.Resampling.LANCZOS), dtype=np.int16)
    bits = (gray[:, 1:] > gray[:, :-1]).flatten()
    u64 = 0
    for b in bits:
        u64 = (u64 << 1) | int(b)
    return u64 - (1 << 64) if u64 >= (1 << 63) else u64


def hamming_distance_64(a: int, b: int) -> int:
    return ((a & 0xFFFFFFFFFFFFFFFF) ^ (b & 0xFFFFFFFFFFFFFFFF)).bit_count()


def _umeyama_align_224(bgr: np.ndarray, pts5: np.ndarray) -> np.ndarray:
    src = pts5.astype(np.float64)
    dst = _ARC_REF_5PTS_224.astype(np.float64)
    src_mean, dst_mean = src.mean(axis=0), dst.mean(axis=0)
    src_c, dst_c = src - src_mean, dst - dst_mean
    cov = (dst_c.T @ src_c) / 5.0
    u, s, vt = np.linalg.svd(cov)
    d = np.ones(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        d[-1] = -1.0
    r = u @ np.diag(d) @ vt
    scale = float(np.sum(s * d) / max(np.sum(src_c ** 2) / 5.0, 1e-8))
    t = dst_mean - scale * (r @ src_mean)
    m = np.hstack([scale * r, t.reshape(2, 1)]).astype(np.float32)
    return cv2.warpAffine(bgr, m, (224, 224), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - np.max(x))
    return e / np.sum(e)


def _load_models(models_dir: Path):
    global _YUNET, _FAIRFACE, _SIGLIP
    with _MODEL_LOCK:
        if _YUNET is None:
            _YUNET = cv2.FaceDetectorYN.create(str(models_dir / "face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.58, 0.30, 5000)
        if _FAIRFACE is None and (models_dir / "fairface_age_gender_fp16.onnx").exists():
            _FAIRFACE = cv2.dnn.readNetFromONNX(str(models_dir / "fairface_age_gender_fp16.onnx"))
        if _SIGLIP is None and (models_dir / "ai_vs_human_siglip_q8.onnx").exists():
            _SIGLIP = ort.InferenceSession(str(models_dir / "ai_vs_human_siglip_q8.onnx"), providers=["CPUExecutionProvider"])


def evaluate_photo_category_fit(
    category_slug: str | None, metrics: dict, capture_source: str = "gallery_upload"
) -> tuple[CheckItem | None, list[str]]:
    slug = (category_slug or "").strip().lower()
    if not slug or "estimated_age" not in metrics:
        return None, []
    age = float(metrics["estimated_age"])
    m_prob, f_prob = float(metrics["male_prob"]), float(metrics["female_prob"])
    p_child, p_adult = float(metrics.get("p_child", 0.0)), float(metrics.get("p_adult", 0.0))
    p_50, p_sen = float(metrics.get("p_age_50_plus", 0.0)), float(metrics.get("p_senior", 0.0))
    flags: list[str] = []
    hard_msg: str | None = None

    if slug == "men":
        if f_prob >= 0.82 or (age < 13.5 and p_child >= 0.72):
            hard_msg = "Uploaded portrait does not match the Men (18+ Male) division."
        elif f_prob >= 0.60:
            flags.append("PHOTO_GENDER_REVIEW")
        elif age < 16.5:
            flags.append("PHOTO_AGE_REVIEW")
    elif slug == "women":
        if m_prob >= 0.82 or (age < 13.5 and p_child >= 0.72):
            hard_msg = "Uploaded portrait does not match the Women (18+ Female) division."
        elif m_prob >= 0.60:
            flags.append("PHOTO_GENDER_REVIEW")
        elif age < 16.5:
            flags.append("PHOTO_AGE_REVIEW")
    elif slug in ("boys", "girls"):
        wrong_g = f_prob if slug == "boys" else m_prob
        if wrong_g >= 0.84 or (age >= 24.0 and p_adult >= 0.82):
            hard_msg = f"Uploaded portrait does not match the {slug.title()} (Under-18) division."
        elif wrong_g >= 0.62:
            flags.append("PHOTO_GENDER_REVIEW")
        elif age >= 19.5:
            flags.append("PHOTO_AGE_REVIEW")
    elif slug == "senior-citizen":
        if age < 42.0 and p_50 < 0.20:
            hard_msg = "Uploaded portrait does not match the Senior Citizen (60+) division."
        elif age < 54.0 and p_sen < 0.35:
            flags.append("PHOTO_AGE_REVIEW")

    if hard_msg:
        if capture_source == "live_camera":
            flags.append("PHOTO_AGE_REVIEW")
            return CheckItem("category_eligibility", True, "Live camera portrait queued for desk review."), flags
        return CheckItem("category_eligibility", False, hard_msg), flags
    return CheckItem("category_eligibility", True, "Portrait matches division profile."), flags


def analyze_photo_bytes(
    raw: bytes, models_dir: Path, category_slug: str | None = None, capture_source: str = "gallery_upload"
) -> PhotoAnalysis:
    if not raw or len(raw) > MAX_RAW_BYTES or not detect_magic_mime(raw):
        raise ValueError("Upload a valid JPEG, PNG, or WebP portrait under 8 MB.")

    low_head = raw[:65536].lower()
    has_ai_meta = any(tok in low_head for tok in _AI_META_MARKERS)

    pil = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    w, h = pil.size
    if w < 240 or h < 240:
        raise ValueError("Photo resolution must be at least 240x240 pixels.")
    if max(w, h) > 1600:
        pil.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        w, h = pil.size

    buf = io.BytesIO()
    pil.save(buf, format="JPEG", quality=90, optimize=True)  # Strips all EXIF/GPS/XMP metadata
    clean_jpeg = buf.getvalue()
    sha256_hex = hashlib.sha256(clean_jpeg).hexdigest()
    full_dhash = compute_dhash_64(pil)

    _load_models(models_dir)
    bgr = cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)
    scale = min(1.0, 640.0 / max(w, h))
    resized = cv2.resize(bgr, (int(w * scale), int(h * scale))) if scale < 1.0 else bgr

    with _MODEL_LOCK:
        _YUNET.setInputSize((resized.shape[1], resized.shape[0]))
        _, dets = _YUNET.detect(resized)

    faces = [] if dets is None else (dets[:, :14] / scale)
    checks: list[CheckItem] = []
    flags: list[str] = []

    if len(faces) != 1:
        msg = "No clear face detected." if len(faces) == 0 else "Group photo detected — upload a solo portrait."
        checks.append(CheckItem("solo_face", False, msg))
        return PhotoAnalysis(False, clean_jpeg, sha256_hex, full_dhash, None, {}, flags, checks)
    checks.append(CheckItem("solo_face", True, "Single participant face detected."))

    fx, fy, fw, fh = faces[0][:4]
    pts5 = faces[0][4:14].reshape(5, 2)
    min_ratio = 0.11 if capture_source == "live_camera" else 0.14
    eye_dx, eye_dy = pts5[1][0] - pts5[0][0], pts5[1][1] - pts5[0][1]
    roll_deg = abs(math.degrees(math.atan2(eye_dy, max(eye_dx, 1.0))))
    yaw_ratio = (pts5[2][0] - pts5[0][0]) / max(eye_dx, 1.0)
    clipped = any(px < w * 0.015 or px > w * 0.985 or py < h * 0.015 or py > h * 0.985 for px, py in pts5)

    framing_ok = (max(fw / w, fh / h) >= min_ratio) and not clipped and roll_deg <= 28.0 and (-0.25 <= yaw_ratio <= 1.25)
    checks.append(CheckItem("framing_pose", framing_ok, "Face centered and upright." if framing_ok else "Center your face upright without edge cropping."))

    # Face ROI Sharpness, Brightness & Cropped-Face dHash
    pad_x, pad_y = int(fw * 0.25), int(fh * 0.25)
    x1, y1 = max(0, int(fx) - pad_x), max(0, int(fy) - pad_y)
    x2, y2 = min(w, int(fx + fw) + pad_x), min(h, int(fy + fh) + pad_y)
    face_crop_pil = pil.crop((x1, y1, x2, y2))
    face_dhash = compute_dhash_64(face_crop_pil)

    roi_gray = cv2.resize(cv2.cvtColor(bgr[max(0, int(fy)):min(h, int(fy + fh)), max(0, int(fx)):min(w, int(fx + fw))], cv2.COLOR_BGR2GRAY), (200, 200))
    sharpness = float(cv2.Laplacian(roi_gray, cv2.CV_64F).var())
    brightness, contrast = float(roi_gray.mean()), float(roi_gray.std())
    min_sharp = 16.0 if capture_source == "live_camera" else 30.0
    qual_ok = sharpness >= min_sharp and (40.0 <= brightness <= 235.0) and contrast >= 18.0
    checks.append(CheckItem("image_quality", qual_ok, "Sharp and well-lit." if qual_ok else "Photo is blurry, too dark, or washed out."))

    metrics: dict = {"sharpness": round(sharpness, 1), "brightness": round(brightness, 1), "capture_source": capture_source}

    # SigLIP Q8 Synthetic / AI-Generated Portrait Check
    ai_ok = not has_ai_meta
    if _SIGLIP is not None and ai_ok:
        rgb_224 = np.asarray(pil.resize((224, 224), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        chw = np.transpose((rgb_224 - 0.5) / 0.5, (2, 0, 1))[None, ...]
        logits = _SIGLIP.run(None, {_SIGLIP.get_inputs()[0].name: chw})[0][0]
        p_ai = float(_softmax(logits)[0])
        metrics["ai_score"] = round(p_ai, 4)
        if capture_source != "live_camera" and p_ai >= 0.85:
            ai_ok = False
        elif p_ai >= 0.60:
            flags.append("PHOTO_AI_REVIEW")
    checks.append(CheckItem("authenticity", ai_ok, "Real camera portrait." if ai_ok else "AI-generated or synthetic avatars are not permitted."))

    # FairFace FP16 Age & Gender Classification (Race Logits [0:7] Discarded)
    if _FAIRFACE is not None:
        aligned = _umeyama_align_224(bgr, pts5)
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        blobs = []
        for img224 in (aligned, cv2.flip(aligned, 1)):
            rgb = cv2.cvtColor(img224, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            blobs.append(np.transpose((rgb - mean) / std, (2, 0, 1)))
        with _MODEL_LOCK:
            _FAIRFACE.setInput(np.stack(blobs, axis=0))
            out = _FAIRFACE.forward()
        g_probs = np.mean([_softmax(out[0, 7:9]), _softmax(out[1, 7:9])], axis=0)
        a_probs = np.mean([_softmax(out[0, 9:18]), _softmax(out[1, 9:18])], axis=0)
        metrics.update({
            "male_prob": round(float(g_probs[0]), 4),
            "female_prob": round(float(g_probs[1]), 4),
            "predicted_gender": "Male" if g_probs[0] >= g_probs[1] else "Female",
            "estimated_age": round(float(np.sum(a_probs * _AGE_MIDPOINTS)), 1),
            "p_child": round(float(np.sum(a_probs[:3])), 4),
            "p_adult": round(float(np.sum(a_probs[3:])), 4),
            "p_age_50_plus": round(float(np.sum(a_probs[6:])), 4),
            "p_senior": round(float(np.sum(a_probs[7:])), 4),
        })
        cat_chk, cat_flags = evaluate_photo_category_fit(category_slug, metrics, capture_source)
        if cat_chk:
            checks.append(cat_chk)
        flags.extend(cat_flags)

    passed = all(c.passed for c in checks)
    return PhotoAnalysis(passed, clean_jpeg, sha256_hex, full_dhash, face_dhash, metrics, flags, checks)
```

---

## 2. `frontend/src/lib/imageCompress.ts` — EXIF-Preserving Client Auto-Downscaler

```typescript
/** Keep camera files <= 3.5 MB untouched so original camera EXIF survives authenticity checks! */
const PASSTHROUGH_MAX_BYTES = 3.5 * 1024 * 1024;
const MAX_DIMENSION_PX = 1800;

export async function preparePortraitForUpload(file: File): Promise<File> {
  if (file.size <= PASSTHROUGH_MAX_BYTES && /^image\/(jpeg|png|webp)$/i.test(file.type)) {
    return file;
  }
  const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
  const scale = Math.min(1, MAX_DIMENSION_PX / Math.max(bitmap.width, bitmap.height));
  const w = Math.max(240, Math.round(bitmap.width * scale));
  const h = Math.max(240, Math.round(bitmap.height * scale));

  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    bitmap.close();
    return file;
  }
  ctx.drawImage(bitmap, 0, 0, w, h);
  bitmap.close();

  const encode = (quality: number) =>
    new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality));

  let blob = await encode(0.88);
  if (blob && blob.size > 4.5 * 1024 * 1024) {
    blob = await encode(0.76);
  }
  if (!blob) return file;
  const baseName = file.name.replace(/\.[^.]+$/, '') || 'portrait';
  return new File([blob], `${baseName}.jpg`, { type: 'image/jpeg' });
}
```


---

## 3. `backend/app/services/id_card_validation.py` — Child ID Card Validator & `AES-256-GCM` Vault

```python
from dataclasses import dataclass
import hashlib, io, os, re
from pathlib import PurePath
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from PIL import Image as PILImage, ImageOps as PILImageOps
from pypdf import PdfReader

MAX_ID_CARD_BYTES = 5 * 1024 * 1024
MIN_ID_IMAGE_W, MIN_ID_IMAGE_H = 240, 160
MAX_PDF_PAGES = 10
_ID_CARD_SALT = b"kpl2027-kalpataru-aura-child-id-card-salt-v1"
_ID_CARD_INFO = b"kpl2027-child-id-card-aes256gcm-key-v1"
_ID_CARD_AAD = b"kpl2027:registration_id_card:v1"
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class ValidatedIdCard:
    sanitized_bytes: bytes
    mime_type: str
    safe_filename: str
    sha256_hash: str


def _derive_id_key(secret: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=_ID_CARD_SALT, info=_ID_CARD_INFO).derive(secret.encode())


def encrypt_id_card_bytes(raw_bytes: bytes, secret: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(_derive_id_key(secret)).encrypt(nonce, raw_bytes, _ID_CARD_AAD)


def decrypt_id_card_bytes(encrypted_blob: bytes, secret: str) -> bytes:
    if not encrypted_blob or len(encrypted_blob) < 29:
        raise ValueError("Corrupted encrypted ID card payload.")
    return AESGCM(_derive_id_key(secret)).decrypt(encrypted_blob[:12], encrypted_blob[12:], _ID_CARD_AAD)


def validate_and_sanitize_id_card(raw_bytes: bytes, original_filename: str | None = None) -> ValidatedIdCard:
    if not raw_bytes or len(raw_bytes) > MAX_ID_CARD_BYTES:
        raise ValueError("ID card file must be non-empty and <= 5 MB.")
    stem = _SAFE_FILENAME_RE.sub("_", PurePath(original_filename or "child-id").stem).strip("._-") or "child-id"

    if raw_bytes.startswith(b"%PDF-"):
        reader = PdfReader(io.BytesIO(raw_bytes))
        if reader.is_encrypted or not (1 <= len(reader.pages) <= MAX_PDF_PAGES):
            raise ValueError(f"PDF must be unencrypted and contain 1..{MAX_PDF_PAGES} pages.")
        return ValidatedIdCard(raw_bytes, "application/pdf", f"{stem[:120]}.pdf", hashlib.sha256(raw_bytes).hexdigest())

    is_img = raw_bytes[:3] == b"\xff\xd8\xff" or raw_bytes[:8] == b"\x89PNG\r\n\x1a\n" or (
        len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP"
    )
    if not is_img:
        raise ValueError("Unsupported format. Upload JPG, PNG, WebP, or PDF.")
    PILImage.MAX_IMAGE_PIXELS = 25_000_000
    with PILImage.open(io.BytesIO(raw_bytes)) as img:
        rgb = PILImageOps.exif_transpose(img).convert("RGB")
        if rgb.width < MIN_ID_IMAGE_W or rgb.height < MIN_ID_IMAGE_H:
            raise ValueError(f"ID card image must be at least {MIN_ID_IMAGE_W}x{MIN_ID_IMAGE_H} px.")
        rgb.thumbnail((2000, 2000), PILImage.Resampling.LANCZOS)
        out = io.BytesIO()
        rgb.save(out, format="JPEG", quality=88, optimize=True)
        clean = out.getvalue()
    return ValidatedIdCard(clean, "image/jpeg", f"{stem[:120]}.jpg", hashlib.sha256(clean).hexdigest())
```

---

## 4. Live Browser Camera Luma-Motion Liveness Helper (`PlayerPhotoUpload.tsx`)

```typescript
/** Samples two 32x32 grayscale frames 180ms apart to compute live_frame_delta for webcam liveness. */
export async function captureLiveWebcamPortraitWithDelta(video: HTMLVideoElement): Promise<{
  file: File;
  frameDelta: number;
}> {
  const sampleLuma = (): Float32Array => {
    const c = document.createElement('canvas');
    c.width = 32;
    c.height = 32;
    const ctx = c.getContext('2d')!;
    ctx.drawImage(video, 0, 0, 32, 32);
    const { data } = ctx.getImageData(0, 0, 32, 32);
    const luma = new Float32Array(1024);
    for (let i = 0; i < 1024; i++) {
      luma[i] = 0.299 * data[i * 4] + 0.587 * data[i * 4 + 1] + 0.114 * data[i * 4 + 2];
    }
    return luma;
  };

  const f1 = sampleLuma();
  await new Promise((r) => setTimeout(r, 180));
  const f2 = sampleLuma();
  let diffSum = 0;
  for (let i = 0; i < 1024; i++) diffSum += Math.abs(f2[i] - f1[i]);
  const frameDelta = Number((diffSum / 1024).toFixed(3));

  const out = document.createElement('canvas');
  out.width = video.videoWidth || 720;
  out.height = video.videoHeight || 900;
  out.getContext('2d')!.drawImage(video, 0, 0, out.width, out.height);
  const blob = await new Promise<Blob>((res, rej) =>
    out.toBlob((b) => (b ? res(b) : rej(new Error('Capture failed'))), 'image/jpeg', 0.92),
  );
  return { file: new File([blob], 'live-camera-portrait.jpg', { type: 'image/jpeg' }), frameDelta };
}
```
