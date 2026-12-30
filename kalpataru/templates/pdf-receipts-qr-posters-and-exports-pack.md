# Template Pack 5 — `DejaVuSans` `₹` A4 Receipt PDF, QR Poster, Indian Words & Safe CSV

> **Back to Blueprint:** [../BLUEPRINT.md](../BLUEPRINT.md) • **Reference:** [05-onfees-2027-ui-pdfs-qr-posters-and-exports.md](../references/05-onfees-2027-ui-pdfs-qr-posters-and-exports.md)

Drop-in ReportLab `DejaVuSans` Unicode `₹` (`U+20B9`) font registrar, Indian Lakh/Crore `number_words.py`, 1-page Dual-Zone A4 Receipt PDF (`4:5` portrait + physical receipt-book voucher), A4 Notice-Board QR Poster (`ERROR_CORRECT_H` + `localhost` guard), and CSV formula-injection sanitizer.

---

## 1. `backend/app/services/pdf_fonts.py` — Bundled `DejaVuSans` TTF Registration for `₹`

```python
from pathlib import Path
import threading
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_REGULAR = "DejaVuSans"
FONT_BOLD = "DejaVuSans-Bold"
FONT_MONO = "DejaVuSansMono"
_LOCK = threading.Lock()
_REGISTERED = False


def ensure_pdf_fonts_registered(fonts_dir: Path) -> None:
    """Registers UTF-8 TTF fonts supporting ₹ (U+20B9); safe across worker threads."""
    global _REGISTERED
    if _REGISTERED:
        return
    with _LOCK:
        if _REGISTERED:
            return
        pdfmetrics.registerFont(TTFont(FONT_REGULAR, str(fonts_dir / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont(FONT_BOLD, str(fonts_dir / "DejaVuSans-Bold.ttf")))
        pdfmetrics.registerFont(TTFont(FONT_MONO, str(fonts_dir / "DejaVuSansMono.ttf")))
        _REGISTERED = True
```

---

## 2. `backend/app/services/number_words.py` — Indian `Crore` / `Lakh` Rupee Phrasing

```python
_ONES = (
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
    "Seventeen", "Eighteen", "Nineteen",
)
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")


def _two_digits(n: int) -> str:
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return _TENS[t] if o == 0 else f"{_TENS[t]} {_ONES[o]}"


def _indian_integer_words(n: int) -> str:
    if n == 0:
        return "Zero"
    parts: list[str] = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1_000)
    hundred, rem = divmod(n, 100)
    if crore:
        parts.append(f"{_indian_integer_words(crore)} Crore")
    if lakh:
        parts.append(f"{_two_digits(lakh)} Lakh")
    if thousand:
        parts.append(f"{_two_digits(thousand)} Thousand")
    if hundred:
        parts.append(f"{_ONES[hundred]} Hundred")
    if rem:
        parts.append(_two_digits(rem))
    return " ".join(parts)


def paise_to_rupees_in_words(paise: int) -> str:
    rupees, rem = divmod(max(0, int(paise)), 100)
    if rem == 0:
        return f"Rupees {_indian_integer_words(rupees)} Only"
    return f"Rupees {_indian_integer_words(rupees)} and {_two_digits(rem)} Paise Only"
```

---

## 3. `backend/app/services/pdf_receipt.py` — 1-Page Dual-Zone A4 Official Receipt PDF

```python
import io
from pathlib import Path
from PIL import Image, ImageOps
import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from .number_words import paise_to_rupees_in_words
from .pdf_fonts import FONT_BOLD, FONT_MONO, FONT_REGULAR, ensure_pdf_fonts_registered

ONFEES_BLUE = colors.HexColor("#3C69B3")
ONFEES_NAVY = colors.HexColor("#162F59")
ONFEES_GREEN = colors.HexColor("#37B558")
RECEIPT_RED = colors.HexColor("#C81E1E")


def _crop_4_by_5_portrait(jpeg_bytes: bytes) -> ImageReader:
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(jpeg_bytes))).convert("RGB")
    w, h = img.size
    target_ratio = 4.0 / 5.0
    if (w / h) > target_ratio:
        new_w = int(h * target_ratio)
        left = (w - new_w) // 2
        img = img.crop((left, 0, left + new_w, h))
    else:
        new_h = int(w / target_ratio)
        top = max(0, (h - new_h) // 4)
        img = img.crop((0, top, w, min(h, top + new_h)))
    img = img.resize((320, 400), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=90)
    out.seek(0)
    return ImageReader(out)


def render_official_a4_receipt_pdf(
    *,
    fonts_dir: Path,
    league_title: str,
    receipt_no: int,
    sequence_no: int | None,
    category_name: str,
    full_name: str,
    flat_display: str,
    paid_date_ist: str,
    base_fee_paise: int,
    convenience_fee_paise: int,
    payment_ref: str,
    verify_url: str,
    portrait_bytes: bytes | None = None,
) -> bytes:
    """Renders a guaranteed 1-page A4 PDF: Top Registration Summary + Bottom Physical Receipt Voucher."""
    ensure_pdf_fonts_registered(fonts_dir)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    pw, ph = A4
    margin = 14 * mm

    # Top 72% Blue / 28% Green OnFees Accent Bar
    c.setFillColor(ONFEES_BLUE)
    c.rect(0, ph - 4 * mm, pw * 0.72, 4 * mm, stroke=0, fill=1)
    c.setFillColor(ONFEES_GREEN)
    c.rect(pw * 0.72, ph - 4 * mm, pw * 0.28, 4 * mm, stroke=0, fill=1)

    # Top Zone: Registration Dossier + 4:5 Portrait + Serial #N
    c.setFillColor(ONFEES_NAVY)
    c.setFont(FONT_BOLD, 14)
    c.drawString(margin, ph - 18 * mm, league_title[:56])
    c.setFont(FONT_REGULAR, 9.5)
    c.drawString(margin, ph - 24 * mm, f"Confirmed Division: {category_name}  •  Serial #{sequence_no or '—'}")

    if portrait_bytes:
        c.drawImage(_crop_4_by_5_portrait(portrait_bytes), pw - margin - 29 * mm, ph - 56 * mm, 29 * mm, 36.25 * mm)
        c.setStrokeColor(ONFEES_BLUE)
        c.rect(pw - margin - 29 * mm, ph - 56 * mm, 29 * mm, 36.25 * mm, stroke=1, fill=0)

    rows = [
        ("Participant Name", full_name[:78]),
        ("Wing / Flat No.", flat_display),
        ("Entry Fee", f"₹{base_fee_paise // 100:,}"),
        ("Payment Reference", payment_ref),
    ]
    y = ph - 36 * mm
    for label, val in rows:
        c.setFont(FONT_REGULAR, 8.5)
        c.setFillColor(colors.HexColor("#516583"))
        c.drawString(margin, y, f"{label}:")
        c.setFont(FONT_BOLD, 9.5)
        c.setFillColor(ONFEES_NAVY)
        c.drawString(margin + 38 * mm, y, val)
        y -= 7 * mm

    # Dashed Perforation Line
    cut_y = 128 * mm
    c.setDash(3, 3)
    c.setStrokeColor(colors.HexColor("#B4C5DC"))
    c.line(margin, cut_y, pw - margin, cut_y)
    c.setDash()

    # Bottom Zone: Physical Receipt-Book Replica Voucher
    box_x, box_y, box_w, box_h = margin, 18 * mm, pw - 2 * margin, 102 * mm
    c.setFillColor(colors.HexColor("#FAFBFD"))
    c.setStrokeColor(ONFEES_BLUE)
    c.setLineWidth(1.2)
    c.roundRect(box_x, box_y, box_w, box_h, 3 * mm, stroke=1, fill=1)

    # Horizontally Condensed League Header (0.78x) + Red Receipt No.
    c.saveState()
    c.translate(box_x + 6 * mm, box_y + box_h - 12 * mm)
    c.scale(0.78, 1.0)
    c.setFillColor(ONFEES_NAVY)
    c.setFont(FONT_BOLD, 15)
    c.drawString(0, 0, league_title.upper())
    c.restoreState()

    c.setFillColor(RECEIPT_RED)
    c.setFont(FONT_MONO, 12)
    c.drawRightString(box_x + box_w - 6 * mm, box_y + box_h - 12 * mm, f"Receipt No. {receipt_no}")

    c.setFillColor(ONFEES_NAVY)
    c.setFont(FONT_REGULAR, 9.5)
    c.drawRightString(box_x + box_w - 6 * mm, box_y + box_h - 20 * mm, f"Date: {paid_date_ist}")
    c.drawString(box_x + 6 * mm, box_y + box_h - 32 * mm, f"Received with thanks from: {full_name[:65]} ({flat_display})")
    c.drawString(box_x + 6 * mm, box_y + box_h - 42 * mm, f"The sum of: {paise_to_rupees_in_words(base_fee_paise)}")
    c.drawString(box_x + 6 * mm, box_y + box_h - 52 * mm, f"Towards: {category_name} Registration")

    # Bordered ₹ Amount Box + Convenience Fee Note + Verification QR
    c.setFont(FONT_BOLD, 13)
    c.roundRect(box_x + 6 * mm, box_y + 12 * mm, 44 * mm, 12 * mm, 2 * mm, stroke=1, fill=0)
    c.drawString(box_x + 10 * mm, box_y + 16 * mm, f"₹ {base_fee_paise // 100:,}/-")
    if convenience_fee_paise > 0:
        c.setFont(FONT_REGULAR, 7.5)
        c.drawString(box_x + 6 * mm, box_y + 6 * mm, f"* Online convenience charge + 18% GST: ₹{convenience_fee_paise / 100:.2f}")

    qr_img = qrcode.make(verify_url, error_correction=qrcode.constants.ERROR_CORRECT_M, border=2).convert("RGB")
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    c.drawImage(ImageReader(qr_buf), box_x + box_w - 30 * mm, box_y + 8 * mm, 22 * mm, 22 * mm)

    c.showPage()
    c.save()
    return buf.getvalue()
```

---

## 4. `pdf_poster.py` (`localhost` Guard) & `csv_export.py` (Formula-Injection Sanitizer)

```python
import csv, io
from pathlib import Path
from urllib.parse import urlparse
import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from .pdf_fonts import FONT_BOLD, FONT_MONO, FONT_REGULAR, ensure_pdf_fonts_registered

_DANGEROUS_CSV_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def is_localhost_base_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or host.endswith(".local")


def render_qr_poster_pdf(*, fonts_dir: Path, title: str, fee_label: str, register_url: str) -> bytes:
    """Generates a print-ready A4 Notice-Board QR Poster with ERROR_CORRECT_H (30% damage recovery)."""
    ensure_pdf_fonts_registered(fonts_dir)
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=12, border=4)
    qr.add_data(register_url)
    qr.make(fit=True)
    qr_buf = io.BytesIO()
    qr.make_image(fill_color="#162F59", back_color="white").convert("RGB").save(qr_buf, format="PNG")
    qr_buf.seek(0)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    pw, ph = A4
    if is_localhost_base_url(register_url):
        c.setFont(FONT_BOLD, 10)
        c.drawCentredString(pw / 2, ph - 12 * mm, "WARNING: LOCALHOST URL — SET PUBLIC_BASE_URL BEFORE PRINTING")

    c.setFont(FONT_BOLD, 24)
    c.drawCentredString(pw / 2, ph - 38 * mm, title[:42])
    c.setFont(FONT_BOLD, 15)
    c.drawCentredString(pw / 2, ph - 50 * mm, f"Entry Fee: {fee_label}  •  Scan to Register")
    qr_size = 96 * mm
    c.drawImage(ImageReader(qr_buf), (pw - qr_size) / 2, ph / 2 - 42 * mm, qr_size, qr_size)
    c.setFont(FONT_MONO, 10)
    c.drawCentredString(pw / 2, 34 * mm, register_url)
    c.setFont(FONT_REGULAR, 9)
    c.drawCentredString(pw / 2, 18 * mm, "Powered by OnFees • Instant Official PDF Receipt")
    c.showPage()
    c.save()
    return buf.getvalue()


def sanitize_csv_cell(val: object) -> str:
    """Neutralizes spreadsheet DDE/formula execution (=, +, -, @, TAB, CR) even after leading spaces."""
    if val is None:
        return ""
    s = str(val)
    stripped = s.lstrip(" ")
    if stripped and stripped[0] in _DANGEROUS_CSV_PREFIXES:
        return f"'{s}"
    return s


def build_utf8_bom_csv(headers: list[str], rows: list[list[object]]) -> bytes:
    """Prepends UTF-8 BOM (\\ufeff) so Windows Excel renders ₹ and Indian names cleanly."""
    sio = io.StringIO()
    sio.write("\ufeff")
    writer = csv.writer(sio, lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return sio.getvalue().encode("utf-8")
```


---

## 5. `backend/app/services/list_exports.py` — Zero-Dependency OOXML `.xlsx` Builder with Embedded `4:5` Photos

> **Gotcha Prevented:** Microsoft Excel rejects `.xlsx` files as "corrupted" unless `<worksheet>` child tags appear in strict ECMA-376 `CT_Worksheet` order (`sheetData` → `autoFilter` → `hyperlinks` → `drawing`), AND ignores `vertical="center"` on style index `0` (`s="0"`), so normal text cells must use a dedicated non-zero `<xf>` index (`s="8"`).

```python
from dataclasses import dataclass
from decimal import Decimal
import io, re, zipfile
from typing import Sequence
from xml.sax.saxutils import escape
from PIL import Image as PILImage, ImageOps as PILImageOps

_XML_ILLEGAL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_SHEET_INVALID_RE = re.compile(r"[\[\]:*?/\\]")
_EMU_PER_PX = 9525  # 64x80 px portrait = 609600 x 762000 EMU inside 68pt row


@dataclass(frozen=True)
class XlsxEmbeddedImage:
    row_idx_0based: int
    col_idx_0based: int
    jpeg_bytes: bytes
    name: str


@dataclass(frozen=True)
class XlsxHyperlink:
    cell_ref: str
    url: str
    tooltip: str = "Download full-resolution photo"


def prepare_4x5_thumbnail_jpeg(raw_bytes: bytes | None, w: int = 128, h: int = 160) -> bytes | None:
    if not raw_bytes:
        return None
    with PILImage.open(io.BytesIO(raw_bytes)) as img:
        rgb = PILImageOps.exif_transpose(img).convert("RGB")
        cropped = PILImageOps.fit(rgb, (w, h), method=PILImage.Resampling.LANCZOS, centering=(0.5, 0.35))
        out = io.BytesIO()
        cropped.save(out, format="JPEG", quality=86, optimize=True)
        return out.getvalue()


def _col_letter(col_1based: int) -> str:
    chars: list[str] = []
    n = col_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(65 + rem))
    return "".join(reversed(chars))


def _build_drawing_xml(images: Sequence[XlsxEmbeddedImage]) -> tuple[str, str]:
    x0, y0 = 12 * _EMU_PER_PX, 5 * _EMU_PER_PX
    w_emu, h_emu = 64 * _EMU_PER_PX, 80 * _EMU_PER_PX
    anchors, rels = [], []
    for idx, img in enumerate(images, start=1):
        rid = f"rId{idx}"
        anchors.append(
            f'<xdr:twoCellAnchor editAs="twoCell">'
            f"<xdr:from><xdr:col>{img.col_idx_0based}</xdr:col><xdr:colOff>{x0}</xdr:colOff>"
            f"<xdr:row>{img.row_idx_0based}</xdr:row><xdr:rowOff>{y0}</xdr:rowOff></xdr:from>"
            f"<xdr:to><xdr:col>{img.col_idx_0based}</xdr:col><xdr:colOff>{x0 + w_emu}</xdr:colOff>"
            f"<xdr:row>{img.row_idx_0based}</xdr:row><xdr:rowOff>{y0 + h_emu}</xdr:rowOff></xdr:to>"
            f'<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="{idx + 1}" name="{escape(img.name)}"/>'
            f'<xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr></xdr:nvPicPr>'
            f'<xdr:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill>'
            f'<xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{w_emu}" cy="{h_emu}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic><xdr:clientData/></xdr:twoCellAnchor>'
        )
        rels.append(
            f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            f'Target="../media/image{idx}.jpeg"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">{"".join(anchors)}</xdr:wsDr>',
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(rels)}</Relationships>',
    )


def build_photo_roster_xlsx(
    *,
    sheet_name: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
    images: Sequence[XlsxEmbeddedImage] = (),
    photo_col_1based: int | None = None,
    hyperlinks: Sequence[XlsxHyperlink] = (),
) -> bytes:
    """Pure-Python stdlib zipfile .xlsx generator with Cobalt headers, zebra rows, embedded JPEGs & hyperlinks."""
    safe_sheet = (_SHEET_INVALID_RE.sub(" ", sheet_name).strip() or "Registrations")[:31]
    has_images = len(images) > 0
    hl_refs = {h.cell_ref for h in hyperlinks}
    widths = [max(13.5 if i + 1 == photo_col_1based else 10.0, min(44.0, len(str(h)) + 3.0)) for i, h in enumerate(headers)]
    cols_xml = "<cols>" + "".join(f'<col min="{i}" max="{i}" width="{w:.1f}" customWidth="1"/>' for i, w in enumerate(widths, 1)) + "</cols>"

    hdr_xml = "".join(
        f'<c r="{_col_letter(c)}1" s="1" t="inlineStr"><is><t>{escape(_XML_ILLEGAL_RE.sub("", sanitize_csv_cell(h)))}</t></is></c>'
        for c, h in enumerate(headers, 1)
    )
    row_xml = [f'<row r="1" ht="24" customHeight="1">{hdr_xml}</row>']
    for r_off, row in enumerate(rows):
        r_num = r_off + 2
        cells = []
        for c, val in enumerate(row, 1):
            ref = f"{_col_letter(c)}{r_num}"
            style = "3" if ref in hl_refs else "2"
            if val is None or val == "":
                cells.append(f'<c r="{ref}" s="{style}"/>')
            elif isinstance(val, int) and not isinstance(val, bool):
                cells.append(f'<c r="{ref}" s="2"><v>{val}</v></c>')
            elif isinstance(val, Decimal):
                cells.append(f'<c r="{ref}" s="2"><v>{val}</v></c>')
            else:
                txt = escape(_XML_ILLEGAL_RE.sub("", sanitize_csv_cell(val)))
                cells.append(f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{txt}</t></is></c>')
        ht_attr = f'ht="68" customHeight="1"' if has_images else ""
        row_xml.append(f'<row r="{r_num}" {ht_attr}>{"".join(cells)}</row>')

    sheet_rels, next_rid, drawing_tag = [], 1, ""
    if has_images:
        sheet_rels.append(f'<Relationship Id="rId{next_rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing1.xml"/>')
        drawing_tag = f'<drawing r:id="rId{next_rid}"/>'
        next_rid += 1
    hl_tags = []
    for hl in hyperlinks:
        sheet_rels.append(f'<Relationship Id="rId{next_rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="{escape(hl.url)}" TargetMode="External"/>')
        hl_tags.append(f'<hyperlink ref="{hl.cell_ref}" r:id="rId{next_rid}" tooltip="{escape(hl.tooltip)}"/>')
        next_rid += 1

    # Strict ECMA-376 CT_Worksheet child order: sheetData -> autoFilter -> hyperlinks -> drawing
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        f'{cols_xml}<sheetData>{"".join(row_xml)}</sheetData>'
        f'<autoFilter ref="A1:{_col_letter(len(headers))}{len(rows) + 1}"/>'
        f'{f"<hyperlinks>{chr(39).join([])}{str().join(hl_tags)}</hyperlinks>" if hl_tags else ""}{drawing_tag}</worksheet>'
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="3"><font><sz val="10"/><name val="Calibri"/></font><font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        '<font><u/><sz val="10"/><color rgb="FF1D4ED8"/><name val="Calibri"/></font></fonts>'
        '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF3C69B3"/><bgColor indexed="64"/></patternFill></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center"/></xf>'
        '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="center"/></xf></cellXfs></styleSheet>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>' + ('<Default Extension="jpeg" ContentType="image/jpeg"/><Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>' if has_images else "") + '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>')
        zf.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        zf.writestr("xl/workbook.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{escape(safe_sheet)}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        zf.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        if sheet_rels:
            zf.writestr("xl/worksheets/_rels/sheet1.xml.rels", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(sheet_rels)}</Relationships>')
        if has_images:
            d_xml, dr_xml = _build_drawing_xml(images)
            zf.writestr("xl/drawings/drawing1.xml", d_xml)
            zf.writestr("xl/drawings/_rels/drawing1.xml.rels", dr_xml)
            for idx, img in enumerate(images, 1):
                zf.writestr(f"xl/media/image{idx}.jpeg", img.jpeg_bytes)
    return buf.getvalue()
```
