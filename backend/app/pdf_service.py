from datetime import datetime, timezone
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .config import settings

_FONT_REG = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"
_UNICODE_READY = False

for reg_path, bold_path in [
    ("/usr/share/fonts/OpenSans/OpenSans-Regular.ttf", "/usr/share/fonts/OpenSans/OpenSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]:
    if Path(reg_path).exists() and Path(bold_path).exists():
        try:
            pdfmetrics.registerFont(TTFont("UzBridgeSans", reg_path))
            pdfmetrics.registerFont(TTFont("UzBridgeSans-Bold", bold_path))
            _FONT_REG = "UzBridgeSans"
            _FONT_BOLD = "UzBridgeSans-Bold"
            _UNICODE_READY = True
            break
        except Exception:
            pass


def _safe(text: str | None) -> str:
    val = "—" if not text or text in {"NOT_PROVIDED", "UNKNOWN"} else text
    if _UNICODE_READY:
        return val
    return (
        val.replace("‘", "'")
        .replace("’", "'")
        .replace("`", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("—", "-")
        .replace("–", "-")
    )


def wrap(text: str, width: float, font: str = _FONT_REG, size: float = 9.2) -> list[str]:
    lines: list[str] = []
    for paragraph in _safe(text).splitlines() or ["—"]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        line = ""
        for word in words:
            candidate = (line + " " + word).strip()
            if stringWidth(candidate, font, size) <= width:
                line = candidate
            else:
                if line:
                    lines.append(line)
                line = ""
                for ch in word:
                    if line and stringWidth(line + ch, font, size) > width:
                        lines.append(line)
                        line = ""
                    line += ch
        if line:
            lines.append(line)
    return lines or ["—"]


def generate_complaint_pdf(
    complaint,
    citizen,
    call,
    doc,
    notes=None,
    personal_data=None,
    organization=None,
    attachments=None,
    passport_display: str = "NOT_PROVIDED",
    version_stage: str = "ORIGINAL_AI",
) -> Path:
    path = settings.pdf_dir / doc.file_name
    c = Canvas(str(path), pagesize=A4)
    w, h = A4
    page_num = 1
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    def draw_header():
        c.setFillColor(colors.HexColor("#12366c"))
        c.rect(0, h - 64, w, 64, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont(_FONT_BOLD, 15)
        c.drawString(48, h - 32, _safe("ISTE'MOLCHI MUROJAATI"))
        c.setFont(_FONT_REG, 9)
        c.drawString(48, h - 49, _safe("UzBridge AI — Iste'molchilar huquqlarini himoya qilish platformasi"))
        c.setFillColor(colors.HexColor("#64748b"))
        c.setFont(_FONT_REG, 8.2)
        c.drawString(
            48,
            h - 81,
            _safe(
                f"{complaint.complaint_number}     /     {complaint.status}     /     v{doc.version}"
            ),
        )

    def draw_footer():
        c.setStrokeColor(colors.HexColor("#dbe3ed"))
        c.line(48, 45, w - 48, 45)
        c.setFillColor(colors.HexColor("#64748b"))
        c.setFont(_FONT_REG, 7.5)
        c.drawString(
            48,
            31,
            _safe(f"UzBridge AI   /   {generated_at}   /   {complaint.complaint_number}"),
        )
        c.drawRightString(w - 48, 31, f"Sahifa {page_num}")

    draw_header()
    y = h - 106

    def ensure_space(needed: float = 28):
        nonlocal y, page_num
        if y < 65 + needed:
            draw_footer()
            c.showPage()
            page_num += 1
            draw_header()
            y = h - 106

    def title(text: str):
        nonlocal y
        ensure_space(46)
        y -= 8
        c.setFillColor(colors.HexColor("#12366c"))
        c.setFont(_FONT_BOLD, 11.5)
        c.drawString(48, y, _safe(text))
        c.setStrokeColor(colors.HexColor("#e2e8f0"))
        c.line(48, y - 4, w - 48, y - 4)
        y -= 18

    def field(label: str, value: str):
        nonlocal y
        wrapped = wrap(value, w - 224, _FONT_REG, 9.2)
        ensure_space(18)
        c.setFillColor(colors.HexColor("#34445e"))
        c.setFont(_FONT_BOLD, 9.0)
        c.drawString(48, y, _safe(label))
        c.setFont(_FONT_REG, 9.2)
        c.setFillColor(colors.black)
        for line in wrapped:
            ensure_space(14)
            c.setFont(_FONT_REG, 9.2)
            c.setFillColor(colors.HexColor("#182d42"))
            c.drawString(182, y, line)
            y -= 13
        y -= 3

    title("1. FUQARO SHAXSIY VA MANZIL MA'LUMOTLARI")
    field("F.I.Sh.", citizen.full_name if citizen else "NOT_PROVIDED")
    field("Ism", citizen.first_name if citizen else "")
    field("Familiya", citizen.last_name if citizen else "")
    field("Telefon raqami", citizen.phone if citizen else "NOT_PROVIDED")
    field("Pasport / ID", passport_display or (personal_data.passport_masked if personal_data else "NOT_PROVIDED"))
    field("Jinsi", personal_data.gender if personal_data else "Ko'rsatilmagan")
    if personal_data and personal_data.birth_date:
        field("Tug‘ilgan sana", ".".join(reversed(personal_data.birth_date.split("-"))))
    else:
        field("Tug'ilgan yili", str(personal_data.birth_year) if personal_data and personal_data.birth_year else "NOT_PROVIDED")
    if personal_data and personal_data.employment_status not in (None, "", "NOT_PROVIDED", "Ko‘rsatilmagan", "Ko'rsatilmagan"):
        field("Bandlik holati", personal_data.employment_status)
    field("Viloyat", citizen.region if citizen and citizen.region else "NOT_PROVIDED")
    field("Tuman / shahar", citizen.district if citizen and citizen.district else "NOT_PROVIDED")
    field("Mahalla", citizen.mahalla if citizen and citizen.mahalla else "NOT_PROVIDED")
    field(
        "To'liq manzil",
        (personal_data.address if personal_data and personal_data.address else "")
        or (citizen.address if citizen and citizen.address else "")
        or "NOT_PROVIDED",
    )

    title("2. MUROJAAT TASNIFI VA MAS'UL TASHKILOT")
    field("Murojaat raqami", complaint.complaint_number)
    field(
        "Ro'yxatga olingan sana",
        complaint.created_at.strftime("%Y-%m-%d %H:%M") if complaint.created_at else "-",
    )
    field("Asosiy kategoriya", complaint.category)
    field("Subkategoriya", complaint.subcategory or "-")
    field("Ustuvorlik", complaint.priority)
    field("Ro'yxat holati", complaint.status)
    field(
        "Biriktirilgan tashkilot",
        organization.official_name if organization else "Belgilanmagan (NEEDS_ORGANIZATION_REVIEW)",
    )
    if complaint.responsible_department:
        field("Mas'ul bo'lim", complaint.responsible_department)

    title("3. MUROJAATNING TO'LIQ MATNI")
    field("Sarlavha", complaint.title)
    if complaint.incident_location:
        field("Voqea joyi", complaint.incident_location)
    full_original = complaint.original_complaint_text or complaint.description
    field("Fuqaro murojaati (to'liq)", full_original)
    if complaint.manager_edited_text:
        field("Menejer tahrirlagan matn", complaint.manager_edited_text)
    if complaint.manager_formal_text:
        field("Rasmiy tushuntirish xati", complaint.manager_formal_text)
    if complaint.requested_resolution:
        field("Talab etilgan yechim", complaint.requested_resolution)
    if complaint.payment_amount:
        field("To'lov miqdori", complaint.payment_amount)

    title("4. AI XULOSASI VA NUTQ TRANSKRIPTSIYASI")
    field("AI xulosasi", complaint.ai_summary or "AI xulosasi mavjud emas")
    field("Asl transkripsiya", call.transcription if call and call.transcription else "Transkripsiya mavjud emas")

    if attachments:
        title("5. ILOVA QILINGAN HUJJATLAR")
        for att in attachments:
            field(att.file_name, f"{att.mime_type} | {att.file_size} bayt")

    if notes:
        title("6. ICHKI QAYDLAR VA IZOHLAR")
        for n in notes:
            field(n.author_role, n.content)

    draw_footer()
    c.save()
    return path
