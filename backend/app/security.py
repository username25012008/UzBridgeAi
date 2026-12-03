import base64
import hashlib
import re
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken

from .config import settings


ALLOWED_ATTACHMENT_EXTENSIONS = {".pdf", ".docx", ".doc", ".jpg", ".jpeg", ".png", ".txt"}
ALLOWED_ATTACHMENT_MIMES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
    "image/jpeg",
    "image/png",
    "text/plain",
}


def _fernet() -> Fernet:
    raw_key = settings.passport_encryption_key.strip()
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            pass
    digest = hashlib.sha256((settings.jwt_secret + "::uzbridge-passport-key").encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_passport(value: str | None) -> str:
    cleaned = (value or "").strip().upper()
    if not cleaned or cleaned in ("NOT_PROVIDED", "UNKNOWN", "—"):
        return ""
    return _fernet().encrypt(cleaned.encode("utf-8")).decode("utf-8")


def decrypt_passport(token: str | None) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def mask_passport(value: str | None) -> str:
    cleaned = (value or "").strip().upper()
    if not cleaned:
        return "NOT_PROVIDED"
    if len(cleaned) <= 4:
        return "*" * len(cleaned)
    return f"{cleaned[:2]}{'*' * (len(cleaned) - 4)}{cleaned[-2:]}"


def redact_sensitive_text(text: str) -> str:
    """Ensure passport-like patterns (e.g. AA1234567) are masked before external AI calls or logs."""
    return re.sub(r"\b([A-Z]{2})\s?(\d{7,8})\b", r"\1*******", text or "", flags=re.IGNORECASE)


def validate_attachment_file(filename: str, content_type: str | None, size_bytes: int) -> tuple[bool, str]:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
        return False, f"Ruxsat etilmagan fayl turi: {ext or 'noma’lum'}"
    if content_type and content_type not in ALLOWED_ATTACHMENT_MIMES and not content_type.startswith("image/"):
        return False, f"Noto‘g‘ri MIME turi: {content_type}"
    max_bytes = settings.max_attachment_size_mb * 1024 * 1024
    if size_bytes <= 0:
        return False, "Bo‘sh fayl yuklash mumkin emas"
    if size_bytes > max_bytes:
        return False, f"Fayl hajmi {settings.max_attachment_size_mb} MB dan oshmasligi kerak"
    return True, ""
