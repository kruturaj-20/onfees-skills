# Ref 03 — Offline 3-Model ONNX Photo KYC, Perceptual `dHash` & Child ID Vault

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Starter Code:** [onnx-photo-kyc-and-dhash-pack.md](../templates/onnx-photo-kyc-and-dhash-pack.md)

---

## 1. End-to-End Zero-Cloud Photo KYC Pipeline (`services/photo_validation.py`)

Every portrait uploaded via `POST /api/v1/photos/upload` (and re-verified at `POST /create-order`) runs **100% locally on CPU** (`asyncio.to_thread` for concurrency) with zero external Vision API calls or recurring per-image fees:

| Stage | Exact Check & Production Implementation |
| :--- | :--- |
| **1. Magic Bytes & Bomb Guard** | Inspects raw header magic bytes (`\xff\xd8\xff` JPEG, `\x89PNG\r\n\x1a\n` PNG, `RIFF....WEBP` WebP) regardless of `Content-Type` or filename. Rejects `<= 0` or `> 8 MB` raw payloads, `Pillow` `MAX_IMAGE_PIXELS = 25,000,000` decompression bombs, and dimensions `< 240×240 px`. |
| **2. Pre-Strip Metadata Scan + EXIF Re-Encode** | Scans raw EXIF (`Make`/`Model`/`DateTimeOriginal`/`Software`), XMP, C2PA `jumbf`/`c2pa.actions`, and PNG `tEXt`/`iTXt` chunks for AI/editor signatures (`Midjourney`, `DALL-E`, `Stable Diffusion`, `ComfyUI`, `Firefly`, `Photoshop`, `Canva`, `Shutterstock`, `Getty`), then applies `ImageOps.exif_transpose()`, converts to RGB, downscales `> 1600px`, and re-encodes clean EXIF-stripped JPEG (`quality=90`). |
| **3. Model 1 — YuNet Solo Face & Pose (`face_detection_yunet_2023mar.onnx`)** | `cv2.FaceDetectorYN` (`score_threshold=0.58`, `nms_threshold=0.30`, max `640px` inference scale; secondary `0.38` pass catches `>= 4.5%`-area background faces). Enforces **exactly 1 face**, 5-point landmarks inside frame margins, upright head roll, and frontal yaw centering. |
| **4. Occlusion, Meme Text & Sharpness** | Checks YCrCb/HSV skin-tone pixel ratio (`>= 10%`) across nose + cheek patches to reject masks/scarves/hand-covered faces; runs Sobel morphological connected-components to block `>= 6` aligned meme/watermark glyph boxes; computes `200×200` face-ROI Laplacian variance, brightness, and grayscale std-dev contrast. |
| **5. Model 2 — SigLIP Q8 Synthetic Blocker (`ai_vs_human_siglip_q8.onnx`)** | `onnxruntime` (`CPUExecutionProvider`, `224×224` normalized RGB). Hard-rejects gallery portraits with `P(ai) >= 0.85` (or explicit AI C2PA/EXIF metadata); flags borderline `0.60 <= P(ai) < 0.85` (or missing camera EXIF + `P(ai) >= 0.35`) with `PHOTO_AI_REVIEW` for visual committee check. |
| **6. Model 3 — FairFace FP16 Age/Gender (`fairface_age_gender_fp16.onnx`)** | Deterministic Umeyama SVD 5-point similarity transform (`_ARC_REF_5PTS_224`, `padding=0.25`) + horizontal-flip TTA on `cv2.dnn`. Discards race logits `[0:7]`; computes `male_prob`/`female_prob` and expected age across 9 FairFace brackets (`[0-2..70+]`). |

### Bundled Offline Assets Manifest (`backend/app/assets/` — `126.94 MB` Total)
When scaffolding a new project in an empty folder, copy `backend/app/assets/` (`models/`, `fonts/`, `logo.png`, `association_seal.png`, or generate fallback crest via `python -m app.scripts.generate_logo`):
- `models/face_detection_yunet_2023mar.onnx` (`0.22 MB` — OpenCV Zoo YuNet 2023mar)
- `models/fairface_age_gender_fp16.onnx` (`40.64 MB` — FairFace ResNet-34 FP16)
- `models/ai_vs_human_siglip_q8.onnx` (`84.30 MB` — INT8 SigLIP synthetic portrait detector)
- `fonts/DejaVuSans.ttf` (`0.72 MB`), `DejaVuSans-Bold.ttf` (`0.67 MB`), `DejaVuSansMono.ttf` (`0.32 MB`), `DejaVuSansMono-Bold.ttf` (`0.32 MB`)

### Gallery Upload vs Live-Camera Threshold Matrix

| Quality / Pose Metric | `gallery_upload` (Strict) | `live_camera` (`getUserMedia` Selfie) | Rationale |
| :--- | :--- | :--- | :--- |
| **Image Aspect Ratio (`W / H`)** | `[0.44, 1.42]` | `[0.40, 1.85]` | Allows landscape webcam/laptop `16:9` sensors. |
| **Minimum Face Box Ratio** | `>= 14%` of frame | `>= 11%` of frame | Arm's-length phone/laptop selfies sit slightly further back. |
| **Max Eye-Line Roll Tilt** | `<= 28.0°` | `<= 32.0°` | Natural handheld selfie tolerance. |
| **Nose Horizontal Yaw Ratio** | `[-0.25, 1.25]` | `[-0.30, 1.30]` | Blocks side-profile portraits while tolerating slight webcam offset. |
| **200×200 ROI Laplacian Sharpness** | `>= 30.0` | `>= 16.0` | Indoor front-facing webcams have softer sensor optics. |
| **ROI Brightness / Contrast** | `[40, 235]` / `std >= 18.0` | `[34, 242]` / `std >= 14.0` | Forgiving indoor room lighting + `32×32` 180ms luma motion capture. |
| **SigLIP AI / FairFace Mismatch** | Tier-1 Hard `422` Reject | Soft `PHOTO_*_REVIEW` Flag | Genuine live camera capture is never hard-blocked at the desk. |

---

## 2. Two-Tier Category Demographic Rules & Order-Time Swap Protection

`evaluate_photo_category_fit(category_slug, quality_metrics, capture_source)` prevents adults/men/kids registering in the wrong division while avoiding false rejections on youthful seniors or older-looking teens:

| Division (`slug`) | Tier 1: Hard Reject (`422` on Gallery Upload) | Tier 2: Allowed with Soft Admin Flag (`policy_flags`) |
| :--- | :--- | :--- |
| **`men`** (`18+`) | `Female` (`female_prob >= 0.82`) OR child (`age < 13.5` & `p_child >= 0.72`) | `female_prob in [0.60, 0.82)` → `PHOTO_GENDER_REVIEW`; `age < 16.5` → `PHOTO_AGE_REVIEW` |
| **`women`** (`18+`) | `Male` (`male_prob >= 0.82`) OR child (`age < 13.5` & `p_child >= 0.72`) | `male_prob in [0.60, 0.82)` → `PHOTO_GENDER_REVIEW`; `age < 16.5` → `PHOTO_AGE_REVIEW` |
| **`boys`** (`<18`) | `Female` (`female_prob >= 0.84`) OR clear adult (`age >= 24.0` & `p_adult >= 0.82`) | `female_prob >= 0.62` → `PHOTO_GENDER_REVIEW`; `age >= 19.5` → `PHOTO_AGE_REVIEW` |
| **`girls`** (`<18`) | `Male` (`male_prob >= 0.84`) OR clear adult (`age >= 24.0` & `p_adult >= 0.82`) | `male_prob >= 0.62` → `PHOTO_GENDER_REVIEW`; `age >= 19.5` → `PHOTO_AGE_REVIEW` |
| **`senior-citizen`** (`60+`) | Youth/young adult (`age < 42.0` & `p_age_50_plus < 0.20`) | `age < 54.0` & `p_senior < 0.35` → `PHOTO_AGE_REVIEW` |

- **Anti-Swap & Anti-Spoof Enforcement:** `POST /payments/create-order` re-runs `evaluate_photo_category_fit()` on the stored `PlayerPhoto.quality_metrics`, blocking attackers who upload a man's photo with `category_slug="men"` (or omitted) and submit its `photo_id` to `women` or `senior-citizen`. Passing `admin_override=true` on `/photos/upload` is honoured **only** when accompanied by a valid Admin JWT cookie + `X-CSRF-Token`, stamping `"PHOTO_ADMIN_OVERRIDDEN"` in `policy_flags` and writing an `ADMIN_PHOTO_ELIGIBILITY_OVERRIDE` audit log.

---

## 3. 3-Layer Perceptual Duplicate Blocker (`routers/photos.py`)

WhatsApp forwards, screenshots, and gallery re-saves alter JPEG byte streams (`SHA-256` misses 100% of them). Kalpataru blocks duplicate portraits across **three layers** (`check_duplicate_photo`):

| Layer | Column (`player_photos`) | Algorithm & Threshold | What Attack / Mistake It Catches |
| :--- | :--- | :--- | :--- |
| **Layer 1** | `sha256_hash` (`VARCHAR(64)`) | Exact `SHA-256` of normalized RGB JPEG | Identical file uploaded twice across players. |
| **Layer 2** | `dhash_64` (`BIGINT`) | `9×8` LANCZOS grayscale gradient, `Hamming <= 6` | WhatsApp re-compressed, resized, or slightly brightness-shifted copies. |
| **Layer 3** | `face_dhash_64` (`BIGINT`) | `25%`-padded YuNet face crop `9×8` gradient, `Hamming <= 5` | Re-cropped portraits or background-edited copies of the same person's photo. |

- **Scoping & Draft Retry Allowance:** KPL tournament categories dedupe across all KPL divisions (`form_id IS NULL`); Dynamic Forms dedupe within the same `form_id`. If the matching photo belongs to an **unpaid** draft (`PENDING`/`FAILED`) with the same `mobile` or `(flat, name)`, re-upload is allowed cleanly. Unlinked orphan `player_photos` older than `4 hours` are pruned automatically.

---

## 4. Client Compression (`imageCompress.ts`) & Encrypted Child ID Cards (`id_cards.py`)

- **EXIF-Safe Client Compression (`frontend/src/lib/imageCompress.ts`):** Smartphone cameras often produce `5–9 MB` JPEGs. Files `<= 3.5 MB` (`PASSTHROUGH_MAX_BYTES`) are uploaded **untouched** so original camera EXIF `Make`/`Model` stays intact for authenticity verification; files `> 3.5 MB` auto-downscale via `createImageBitmap(file, { imageOrientation: 'from-image' })` to `max 1800px` JPEG (`0.88` quality, `0.76` fallback).
- **Child Age-Proof ID Card Vault (`services/id_card_validation.py`, `routers/id_cards.py`):**
  - Required **only** on `boys` & `girls` categories (`POST /api/v1/id-cards/upload`, `<= 5 MB`).
  - Validates magic bytes for **Images** (`JPEG`/`PNG`/`WebP`, `>= 240×160 px`, max `2000px` LANCZOS, EXIF-stripped) or **PDFs** (`%PDF-` header, parsed via `pypdf.PdfReader`, `1..10` pages, password-protected PDFs rejected with `422`).
  - Encrypted at rest in `registration_id_cards.encrypted_data` using dedicated `HKDF-SHA256` (`salt=b"kpl2027-kalpataru-aura-child-id-card-salt-v1"`) + `AES-256-GCM` (`12B_nonce + ciphertext + 16B_tag`, `AAD = b"kpl2027:registration_id_card:v1"`), unlinked orphans pruned after `2h`, **zero public GET endpoint**, and decrypted exclusively via `GET /api/v1/admin/registrations/{uuid}/id-card` (`Cache-Control: private, no-store`, logged as `ADMIN_VIEW_CHILD_ID_CARD`).
