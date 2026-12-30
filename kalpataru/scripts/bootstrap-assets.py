"""Bootstrap fonts, crest/seal PNGs, and ONNX vision models into a new project's backend/app/assets/.

Usage from any newly scaffolded workspace:
    python ~/.gemini/config/skills/onfees/kalpataru/scripts/bootstrap-assets.py --target ./backend/app/assets --monogram KPL --subtitle 2027
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import urllib.request

LOCAL_REFERENCE_ASSETS = [
    Path(r"E:\Onfees\kpl\backend\app\assets"),
]

YUNET_RELEASE_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/"
    "face_detection_yunet_2023mar.onnx"
)


def _generate_roundel_png(output_path: Path, monogram: str, subtitle: str, size: int = 512) -> None:
    """Render a crisp 2x supersampled OnFees Cobalt/Gold roundel crest when Pillow is installed."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return

    output_path.parent.mkdir(parents=True, exist_ok=True)
    scale = 2
    canvas = size * scale
    img = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    navy = (22, 47, 89, 255)       # #162F59
    ivory = (245, 248, 252, 255)   # #F5F8FC
    green = (55, 181, 88, 255)     # #37B558

    m = int(canvas * 0.04)
    draw.ellipse([m, m, canvas - m, canvas - m], fill=navy)
    r1 = int(canvas * 0.095)
    draw.ellipse([r1, r1, canvas - r1, canvas - r1], outline=green, width=int(canvas * 0.016))
    r2 = int(canvas * 0.13)
    draw.ellipse([r2, r2, canvas - r2, canvas - r2], outline=ivory, width=int(canvas * 0.006))

    font = ImageFont.load_default()
    for candidate in (
        output_path.parent / "fonts" / "DejaVuSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("C:/Windows/Fonts/segoeuib.ttf"),
    ):
        if candidate.exists():
            font = ImageFont.truetype(str(candidate), size=int(canvas * 0.24))
            break

    bbox = draw.textbbox((0, 0), monogram, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((canvas - tw) / 2 - bbox[0], (canvas - th) / 2 - bbox[1] - int(canvas * 0.02)), monogram, fill=ivory, font=font)

    if subtitle:
        sub_font = ImageFont.load_default()
        for candidate in (
            output_path.parent / "fonts" / "DejaVuSans-Bold.ttf",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("C:/Windows/Fonts/segoeuib.ttf"),
        ):
            if candidate.exists():
                sub_font = ImageFont.truetype(str(candidate), size=int(canvas * 0.07))
                break
        sb = draw.textbbox((0, 0), subtitle, font=sub_font)
        sw = sb[2] - sb[0]
        draw.text(((canvas - sw) / 2 - sb[0], int(canvas * 0.70) - sb[1]), subtitle, fill=green, font=sub_font)

    img.resize((size, size), Image.Resampling.LANCZOS).save(output_path, format="PNG", optimize=True)


def bootstrap_assets(target_dir: Path, monogram: str, subtitle: str) -> None:
    (target_dir / "fonts").mkdir(parents=True, exist_ok=True)
    (target_dir / "models").mkdir(parents=True, exist_ok=True)

    # 1. Fast local copy when reference OnFees KPL assets exist on this machine
    for ref in LOCAL_REFERENCE_ASSETS:
        if ref.exists():
            for sub in ("fonts", "models"):
                src_sub = ref / sub
                if src_sub.exists():
                    for f in src_sub.iterdir():
                        dest = target_dir / sub / f.name
                        if f.is_file() and not dest.exists():
                            shutil.copy2(f, dest)
                            print(f"[bootstrap] Copied {sub}/{f.name}")
            for img_name in ("logo.png", "association_seal.png"):
                if (ref / img_name).exists() and not (target_dir / img_name).exists():
                    shutil.copy2(ref / img_name, target_dir / img_name)
                    print(f"[bootstrap] Copied {img_name}")
            break

    # 2. Fallback: copy system DejaVu TTFs on Linux/Docker if still missing
    sys_dejavu = Path("/usr/share/fonts/truetype/dejavu")
    if sys_dejavu.exists():
        for ttf in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf"):
            if (sys_dejavu / ttf).exists() and not (target_dir / "fonts" / ttf).exists():
                shutil.copy2(sys_dejavu / ttf, target_dir / "fonts" / ttf)
                print(f"[bootstrap] Copied system font {ttf}")

    # 3. Fallback: download lightweight YuNet ONNX (220 KB) if missing
    yunet_dest = target_dir / "models" / "face_detection_yunet_2023mar.onnx"
    if not yunet_dest.exists():
        try:
            urllib.request.urlretrieve(YUNET_RELEASE_URL, yunet_dest)
            print("[bootstrap] Downloaded face_detection_yunet_2023mar.onnx")
        except Exception as exc:
            print(f"[bootstrap] Skipped YuNet download ({exc}); place ONNX models in {target_dir / 'models'}")

    # 4. Generate crisp fallback logo.png & association_seal.png if not supplied
    if not (target_dir / "logo.png").exists():
        _generate_roundel_png(target_dir / "logo.png", monogram=monogram, subtitle=subtitle)
        print("[bootstrap] Generated placeholder logo.png")
    if not (target_dir / "association_seal.png").exists():
        _generate_roundel_png(target_dir / "association_seal.png", monogram=monogram, subtitle="OFFICIAL")
        print("[bootstrap] Generated placeholder association_seal.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bootstrap Kalpataru/OnFees fonts, ONNX models, and crests.")
    parser.add_argument("--target", type=Path, default=Path("backend/app/assets"))
    parser.add_argument("--monogram", default="ONF")
    parser.add_argument("--subtitle", default="PORTAL")
    args = parser.parse_args()
    bootstrap_assets(args.target.resolve(), args.monogram, args.subtitle)
