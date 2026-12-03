from abc import ABC, abstractmethod
import json
import re
from typing import Any
import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import ComplaintCategory, ComplaintSubcategory, District, Mahalla, Organization, Region
from .security import redact_sensitive_text


class AIProvider(ABC):
    name: str = "base"
    model_name: str = "base"

    @abstractmethod
    def extract_citizen_information(self, transcript: str, caller_phone: str = "") -> dict[str, Any]:
        pass

    @abstractmethod
    def extract_complaint(self, transcript: str) -> dict[str, Any]:
        pass

    @abstractmethod
    def classify_complaint(
        self, text: str, categories: list[dict], subcategories: list[dict]
    ) -> dict[str, Any]:
        pass

    @abstractmethod
    def detect_region(self, text: str, regions: list[dict]) -> dict[str, Any]:
        pass

    @abstractmethod
    def detect_district(self, text: str, region_id: str | None, districts: list[dict]) -> dict[str, Any]:
        pass

    @abstractmethod
    def suggest_organization(
        self, classification: dict, region_id: str | None, district_id: str | None, organizations: list[dict]
    ) -> dict[str, Any]:
        pass

    @abstractmethod
    def analyze_priority(self, text: str, classification: dict) -> dict[str, Any]:
        pass

    @abstractmethod
    def summarize_complaint(self, text: str) -> str:
        pass

    @abstractmethod
    def generate_formal_text(self, complaint_data: dict) -> str:
        pass


SUBCATEGORY_KEYWORDS: dict[str, tuple[str, list[str]]] = {
    "JKH_ELECTRICITY": ("CAT_JKH", ["elektr", "svet", "tok", "transformator", "kvt", "электро", "свет", "электрич"]),
    "JKH_GAS": ("CAT_JKH", ["gaz", "metan", "propan", "quvur", "газ", "газоснаб"]),
    "JKH_WATER": ("CAT_JKH", ["suv", "ichimlik suvi", "kanalizatsiya", "quvur yoril", "водоснаб", "вода", "канализац"]),
    "JKH_HEATING": ("CAT_JKH", ["issiq suv", "isitish", "otoplenie", "batareya", "отоплен", "горячая вода"]),
    "JKH_MGMT_COMPANIES": ("CAT_JKH", ["shirkat", "boshqaruv kompaniya", "uy-joy", "domkom", "управляющ", "жэк", "тсж"]),
    "JKH_CONSTRUCTION": ("CAT_JKH", ["qurilish", "ta'mir", "ta’mir", "pudratchi", "dom qur", "строител"]),
    "JKH_CAR_PURCHASE": ("CAT_JKH", ["avtomobil xarid", "mashina sotib", "shartnoma mashina", "покупк", "автомобил"]),
    "JKH_CAR_DEALERS": ("CAT_JKH", ["avtosalon", "diler", "yetkazib berish avtomobil", "автосалон"]),
    "JKH_CAR_WARRANTY": ("CAT_JKH", ["kafolat avtomobil", "avtoservis", "garantiya mashina", "гарантий"]),
    "JKH_TRANSPORT": ("CAT_JKH", ["avtobus", "metro", "taksi", "yo‘lovchi", "marshrut", "transport", "пассажир", "автобус"]),
    "TRADE_DEFECTIVE": ("CAT_TRADE", ["nuqson", "sifatsiz", "nosoz", "buzilgan", "brak", "некачествен", "брак"]),
    "TRADE_EXPIRED": ("CAT_TRADE", ["muddati o‘tgan", "muddati o'tgan", "eskirgan", "просроч", "срок годности"]),
    "TRADE_RETURN": ("CAT_TRADE", ["qaytarish", "almashtirish", "14 kun", "pulimni qayt", "возврат", "обмен"]),
    "TRADE_DECEPTION": ("CAT_TRADE", ["aldash", "firib", "kam tort", "tarozi", "обман покупат"]),
    "TRADE_PRICING": ("CAT_TRADE", ["qimmat", "narx", "chegirma yo‘q", "kassa narx", "неправильн", "цены", "ценник"]),
    "TRADE_CATERING": ("CAT_TRADE", ["restoran", "kafe", "oshxona", "ovqat", "ресторан", "кафе"]),
    "TRADE_TOURISM": ("CAT_TRADE", ["mehmonxona", "turizm", "otel", "sayohat", "гостиниц", "туризм"]),
    "FIN_BANKING": ("CAT_FIN_SOC", ["bank", "karta", "komissiya", "o‘tkazma", "hisob raqam", "банк", "карта"]),
    "FIN_CREDITS": ("CAT_FIN_SOC", ["kredit", "qarz", "foiz", "to‘lov", "mikroqarz", "кредит", "платеж"]),
    "FIN_INSURANCE": ("CAT_FIN_SOC", ["sug‘urta", "sug'urta", "polis", "osago", "страхован"]),
    "SOC_MOBILE": ("CAT_FIN_SOC", ["mobil", "sim", "tarif", "sms obuna", "beeline", "ucell", "uzmobile", "мобильн"]),
    "SOC_INTERNET": ("CAT_FIN_SOC", ["internet", "wi-fi", "provayder", "mbit", "uztelecom", "интернет", "провайдер"]),
    "SOC_MEDICAL": ("CAT_FIN_SOC", ["tibbiy", "shifoxona", "klinika", "vrach", "dori", "медицин", "клиник"]),
    "SOC_EDUCATION": ("CAT_FIN_SOC", ["ta’lim", "ta'lim", "o‘quv markaz", "kurs", "universitet", "образоват"]),
    "FIN_LEASING": ("CAT_FIN_SOC", ["lizing", "konsalting", "лизинг", "консалтинг"]),
    "ADS_FALSE": ("CAT_ADS", ["yolg‘on reklama", "yolg'on reklama", "soxta reklama", "ложная реклама"]),
    "ADS_UNRELIABLE": ("CAT_ADS", ["ishonchsiz", "noto‘g‘ri ma’lumot reklama", "недостоверн"]),
    "ADS_MISLEADING": ("CAT_ADS", ["chalg‘ituvchi", "chalg'ituvchi", "вводящая в заблуждение"]),
    "ADS_VIOLATIONS": ("CAT_ADS", ["reklama qonun", "reklama talab", "нарушения требований к рекламе", "banner"]),
    "ADS_UNFAIR": ("CAT_ADS", ["insofsiz reklama", "raqobatchi reklama", "недобросовестная реклама", "reklama"]),
}


class DemoAIProvider(AIProvider):
    name = "demo"
    model_name = "uzbridge-rule-nlp-v2"

    def extract_citizen_information(self, transcript: str, caller_phone: str = "") -> dict[str, Any]:
        text = transcript or ""
        first_name = "NOT_PROVIDED"
        last_name = "NOT_PROVIDED"
        name_match = re.search(
            r"(?:ismim|mening ismim|меня зовут|f\.i\.sh\.?|ism[:\s]+)\s*([A-ZА-ЯЁO‘G‘][a-zа-яёo‘g‘']+(?:\s+[A-ZА-ЯЁO‘G‘][a-zа-яёo‘g‘']+)?)",
            text,
            re.IGNORECASE,
        )
        if name_match:
            parts = name_match.group(1).strip().split()
            first_name = parts[0]
            if len(parts) > 1:
                last_name = parts[1]

        phone_match = re.search(r"(\+?998[\s\-]?\d{2}[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2})", text)
        phone = phone_match.group(1).replace(" ", "").replace("-", "") if phone_match else (caller_phone or "NOT_PROVIDED")

        passport_match = re.search(r"\b([A-Z]{2}\s?\d{7})\b", text.upper())
        passport = passport_match.group(1).replace(" ", "") if passport_match else "NOT_PROVIDED"

        year_match = re.search(r"\b(19[4-9]\d|200[0-9])\b", text)
        birth_year = int(year_match.group(1)) if year_match else None

        gender = "NOT_PROVIDED"
        lower = text.lower()
        if any(w in lower for w in ["ayol", "qiz", "женщина", "она"]):
            gender = "Ayol"
        elif any(w in lower for w in ["erkak", "o‘g‘il", "мужчина", "он "]):
            gender = "Erkak"

        employment = "NOT_PROVIDED"
        if any(w in lower for w in ["ishlayman", "xodim", "работаю"]):
            employment = "Ishlaydi"
        elif any(w in lower for w in ["tadbirkor", "biznes", "предприниматель"]):
            employment = "Tadbirkor"
        elif any(w in lower for w in ["talaba", "студент"]):
            employment = "Talaba"
        elif any(w in lower for w in ["nafaqa", "pensiya", "пенсионер"]):
            employment = "Pensiyada"
        elif any(w in lower for w in ["ishsiz", "безработ"]):
            employment = "Vaqtincha ishsiz"

        address_match = re.search(r"(?:manzil(?:im)?|yashayman|адрес)[:\s]+([^\n\.]{6,120})", text, re.IGNORECASE)
        address_text = address_match.group(1).strip() if address_match else ""

        return {
            "first_name": first_name,
            "last_name": last_name,
            "phone": phone,
            "passport_number": passport,
            "gender": gender,
            "birth_year": birth_year,
            "employment_status": employment,
            "address_text": address_text or "NOT_PROVIDED",
        }

    def extract_complaint(self, transcript: str) -> dict[str, Any]:
        lines = [ln.strip() for ln in (transcript or "").splitlines() if ln.strip()]
        citizen_lines = [
            re.sub(r"^(?:Fuqaro|Гражданин)[^:]*:\s*", "", ln, flags=re.IGNORECASE)
            for ln in lines
            if ln.lower().startswith(("fuqaro", "гражданин"))
        ]
        body = " ".join(citizen_lines).strip() or (transcript or "").strip()
        amount_match = re.search(r"(\d[\d\s]{2,12}\s*(?:so‘m|so'm|sum|сум|usd|\$))", body, re.IGNORECASE)
        date_match = re.search(r"(\d{4}-\d{2}-\d{2}|\d{2}\.\d{2}\.\d{4})", body)
        title = (body[:90] + "...") if len(body) > 90 else (body or "Yangi murojaat")
        return {
            "complaint_title": title,
            "original_complaint_text": body,
            "payment_amount": amount_match.group(1) if amount_match else "",
            "incident_date": date_match.group(1) if date_match else "",
            "requested_resolution": "Qonuniy chora ko‘rish va buzilgan iste’molchi huquqini tiklash",
        }

    def classify_complaint(
        self, text: str, categories: list[dict], subcategories: list[dict]
    ) -> dict[str, Any]:
        lower = (text or "").lower()
        scores: list[tuple[int, str, str, list[str]]] = []
        for sub_code, (cat_code, kws) in SUBCATEGORY_KEYWORDS.items():
            matched = [kw for kw in kws if kw in lower]
            if matched:
                scores.append((len(matched), cat_code, sub_code, matched))

        scores.sort(key=lambda x: x[0], reverse=True)
        if not scores:
            return {
                "category_code": "",
                "subcategory_code": "",
                "secondary_category_codes": [],
                "confidence": 0.42,
                "sentiment": "Neytral",
                "keywords": [],
                "routing_reason": "Matnda aniq kalit so‘zlar yetarli emas; qo‘lda tasniflash talab etiladi.",
            }

        top_hits, cat_code, sub_code, matched_kws = scores[0]
        secondary_cats = []
        for _, sec_cat, _, _ in scores[1:]:
            if sec_cat != cat_code and sec_cat not in secondary_cats:
                secondary_cats.append(sec_cat)

        confidence = min(0.96, 0.72 + 0.08 * top_hits)
        negative_cues = ["yomon", "buzil", "ishlamay", "aldad", "muddati o", "uzil", "kechik", "rad", "плох", "обман", "просроч"]
        sentiment = "Salbiy" if any(c in lower for c in negative_cues) else "Neytral"

        return {
            "category_code": cat_code,
            "subcategory_code": sub_code,
            "secondary_category_codes": secondary_cats,
            "confidence": round(confidence, 2),
            "sentiment": sentiment,
            "keywords": matched_kws[:6],
            "routing_reason": f"Matndagi '{', '.join(matched_kws[:3])}' kalit so‘zlari asosida {sub_code} subkategoriyasi aniqlandi.",
        }

    def detect_region(self, text: str, regions: list[dict]) -> dict[str, Any]:
        lower = (text or "").lower().replace("‘", "'")
        # Pass 1: exact full name match (avoids "Toshkent shahri" shadowing "Toshkent viloyati")
        for r in regions:
            uz = r["name_uz"].lower().replace("‘", "'")
            ru = r["name_ru"].lower()
            if uz in lower or (ru and ru in lower):
                return {"region_id": r["id"], "region_name": r["name_uz"], "confidence": 0.95}
        # Pass 2: stem match
        for r in regions:
            uz = r["name_uz"].lower().replace("‘", "'")
            stem = uz.replace(" viloyati", "").replace(" shahri", "").replace(" respublikasi", "")
            if len(stem) > 3 and stem in lower:
                return {"region_id": r["id"], "region_name": r["name_uz"], "confidence": 0.85}
        return {"region_id": None, "region_name": "", "confidence": 0.0}

    def detect_district(self, text: str, region_id: str | None, districts: list[dict]) -> dict[str, Any]:
        lower = (text or "").lower().replace("‘", "'")
        candidates = [d for d in districts if not region_id or d["region_id"] == region_id]
        for d in candidates:
            uz = d["name_uz"].lower().replace("‘", "'")
            ru = d["name_ru"].lower()
            stem = uz.replace(" tumani", "").replace(" shahri", "")
            if uz in lower or (ru and ru in lower) or (len(stem) > 3 and stem in lower):
                return {"district_id": d["id"], "district_name": d["name_uz"], "confidence": 0.9}
        return {"district_id": None, "district_name": "", "confidence": 0.0}

    def suggest_organization(
        self, classification: dict, region_id: str | None, district_id: str | None, organizations: list[dict]
    ) -> dict[str, Any]:
        return {
            "suggested_organization_id": None,
            "note": "Yakuniy tashkilot backend yo‘naltirish qoidalari (RoutingEngine) orqali aniqlanadi.",
        }

    def analyze_priority(self, text: str, classification: dict) -> dict[str, Any]:
        lower = (text or "").lower()
        if any(k in lower for k in ["shoshilinch", "hayot", "xavfli", "gaz siz", "ruxsatsiz", "срочно", "опасн"]):
            return {"priority": "Shoshilinch"}
        if any(k in lower for k in ["uzil", "muddati o", "aldad", "pul", "kredit", "elektr", "просроч", "деньги"]):
            return {"priority": "Yuqori"}
        return {"priority": "O‘rta"}

    def summarize_complaint(self, text: str) -> str:
        clean = " ".join((text or "").split())
        if not clean:
            return "Murojaat matni kiritilmagan."
        return clean[:240] + ("..." if len(clean) > 240 else "")

    def generate_formal_text(self, complaint_data: dict) -> str:
        return (
            f"Fuqaro {complaint_data.get('citizen_name', 'Noma’lum')} tomonidan "
            f"{complaint_data.get('category', '')} ({complaint_data.get('subcategory', '')}) yo‘nalishida "
            f"taqdim etilgan murojaat bo‘yicha qonunchilik talablari doirasida tekshiruv o‘tkazilishi so‘raladi. "
            f"Asl murojaat mazmuni: {complaint_data.get('description', '')}"
        )


class OpenAICompatibleAIProvider(DemoAIProvider):
    """Supports Unsloth Studio, Qwen, or OpenAI-compatible inference endpoints with strict redaction and validation."""

    def __init__(self) -> None:
        self.name = settings.ai_provider
        self.model_name = settings.ai_model_name

    def classify_complaint(
        self, text: str, categories: list[dict], subcategories: list[dict]
    ) -> dict[str, Any]:
        if not settings.ai_api_base_url:
            return super().classify_complaint(text, categories, subcategories)
        safe_text = redact_sensitive_text(text)
        prompt = {
            "model": settings.ai_model_name,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an Uzbekistan consumer protection classifier. Return ONLY valid JSON with keys: "
                        "category_code, subcategory_code, confidence (0..1), sentiment (Ijobiy|Neytral|Salbiy), "
                        "keywords (list), routing_reason. Select the best match for the caller's problem "
                        "from the following Uzbek directory. If there is no match, return an empty "
                        "subcategory_code and confidence 0.\n"
                        + "\n".join(f"{s['code']}: {s.get('name_uz', '')} / {s.get('name_ru', '')}"
                                    for s in subcategories)
                    ),
                },
                {"role": "user", "content": safe_text},
            ],
        }
        if self.name == "ollama":
            fields = {
                "category_code": {"type": "string", "enum": [""] + [c["code"] for c in categories]},
                "subcategory_code": {"type": "string", "enum": [""] + [s["code"] for s in subcategories]},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "sentiment": {"type": "string", "enum": ["Ijobiy", "Neytral", "Salbiy"]},
                "keywords": {"type": "array", "items": {"type": "string"}},
                "routing_reason": {"type": "string"},
            }
            prompt["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "complaint_classification", "schema": {
                    "type": "object", "properties": fields, "required": list(fields),
                    "additionalProperties": False,
                }},
            }
        headers = {"Content-Type": "application/json"}
        if settings.ai_api_key:
            headers["Authorization"] = f"Bearer {settings.ai_api_key}"
        try:
            resp = requests.post(
                f"{settings.ai_api_base_url.rstrip('/')}/chat/completions",
                json=prompt,
                headers=headers,
                timeout=60 if self.name == "ollama" else 12,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            if isinstance(parsed, dict) and "subcategory_code" in parsed:
                return parsed
        except Exception:
            pass
        return super().classify_complaint(text, categories, subcategories)


def get_ai_provider() -> AIProvider:
    if settings.ai_provider in ("ollama", "openai_compatible", "unsloth", "qwen") and settings.ai_api_base_url:
        return OpenAICompatibleAIProvider()
    return DemoAIProvider()


def run_two_stage_classification(
    db: Session,
    complaint_text: str,
    transcript: str = "",
    address_text: str = "",
    caller_phone: str = "",
    explicit_region_id: str | None = None,
    explicit_district_id: str | None = None,
    explicit_category_id: str | None = None,
    explicit_subcategory_id: str | None = None,
) -> dict[str, Any]:
    provider = get_ai_provider()
    combined_text = redact_sensitive_text(f"{complaint_text}\n{transcript}\n{address_text}")

    cats = db.scalars(select(ComplaintCategory).where(ComplaintCategory.is_active == True)).all()
    subs = db.scalars(select(ComplaintSubcategory).where(ComplaintSubcategory.is_active == True)).all()
    regs = db.scalars(select(Region).where(Region.is_active == True)).all()
    dists = db.scalars(select(District).where(District.is_active == True)).all()
    orgs = db.scalars(select(Organization).where(Organization.is_active == True)).all()

    cat_dicts = [{"id": c.id, "code": c.code, "name_uz": c.name_uz, "name_ru": c.name_ru} for c in cats]
    sub_dicts = [
        {"id": s.id, "category_id": s.category_id, "code": s.code, "name_uz": s.name_uz, "name_ru": s.name_ru}
        for s in subs
    ]
    reg_dicts = [{"id": r.id, "code": r.code, "name_uz": r.name_uz, "name_ru": r.name_ru} for r in regs]
    dist_dicts = [{"id": d.id, "region_id": d.region_id, "name_uz": d.name_uz, "name_ru": d.name_ru} for d in dists]
    org_dicts = [{"id": o.id, "short_name": o.short_name, "region_id": o.region_id, "district_id": o.district_id} for o in orgs]

    # Stage 1: AI extraction & classification (passport extracted for encryption only; never kept in AI text/logs)
    raw_citizen = provider.extract_citizen_information(transcript or complaint_text, caller_phone=caller_phone)
    safe_for_ai = redact_sensitive_text(transcript or complaint_text)
    raw_complaint = provider.extract_complaint(safe_for_ai)
    raw_class = provider.classify_complaint(combined_text, cat_dicts, sub_dicts)
    raw_region = provider.detect_region(combined_text, reg_dicts)
    region_id = explicit_region_id or raw_region.get("region_id")
    raw_district = provider.detect_district(combined_text, region_id, dist_dicts)
    district_id = explicit_district_id or raw_district.get("district_id")
    prio_info = provider.analyze_priority(combined_text, raw_class)
    summary = provider.summarize_complaint(redact_sensitive_text(complaint_text) or safe_for_ai)

    # Stage 2: Strict directory validation
    sub_obj = db.get(ComplaintSubcategory, explicit_subcategory_id) if explicit_subcategory_id else None
    if not sub_obj and raw_class.get("subcategory_code"):
        sub_obj = db.scalar(select(ComplaintSubcategory).where(ComplaintSubcategory.code == raw_class["subcategory_code"]))

    cat_obj = db.get(ComplaintCategory, explicit_category_id) if explicit_category_id else None
    if not cat_obj and sub_obj:
        cat_obj = db.get(ComplaintCategory, sub_obj.category_id)
    if not cat_obj and raw_class.get("category_code"):
        cat_obj = db.scalar(select(ComplaintCategory).where(ComplaintCategory.code == raw_class["category_code"]))

    reg_obj = db.get(Region, region_id) if region_id else None
    dist_obj = db.get(District, district_id) if district_id else None
    if dist_obj and reg_obj and dist_obj.region_id != reg_obj.id:
        dist_obj = None  # prevent mismatched district-region pairs
    if dist_obj and not reg_obj:
        reg_obj = db.get(Region, dist_obj.region_id)

    confidence = float(raw_class.get("confidence", 0.0))
    needs_manual = confidence < settings.ai_confidence_threshold or cat_obj is None or sub_obj is None

    validated = {
        "category_id": cat_obj.id if cat_obj else None,
        "category_code": cat_obj.code if cat_obj else "",
        "category": cat_obj.name_uz if cat_obj else "Aniqlanmagan",
        "category_ru": cat_obj.name_ru if cat_obj else "",
        "subcategory_id": sub_obj.id if sub_obj else None,
        "subcategory_code": sub_obj.code if sub_obj else "",
        "subcategory": sub_obj.name_uz if sub_obj else "Aniqlanmagan",
        "subcategory_ru": sub_obj.name_ru if sub_obj else "",
        "secondary_category_codes": raw_class.get("secondary_category_codes", []),
        "region_id": reg_obj.id if reg_obj else None,
        "region_name": reg_obj.name_uz if reg_obj else "",
        "district_id": dist_obj.id if dist_obj else None,
        "district_name": dist_obj.name_uz if dist_obj else "",
        "priority": prio_info.get("priority", "O‘rta"),
        "sentiment": raw_class.get("sentiment", "Neytral"),
        "keywords": raw_class.get("keywords", []),
        "summary": summary,
        "confidence": confidence,
        "needs_manual_classification": needs_manual,
        "routing_reason": raw_class.get("routing_reason", ""),
        "recommended_action": (
            "Hududiy menejer tomonidan qo‘lda tasniflash talab etiladi"
            if needs_manual
            else "Yo‘naltirish qoidalari bo‘yicha mas’ul tashkilotga biriktirish"
        ),
    }

    provider.suggest_organization(validated, validated["region_id"], validated["district_id"], org_dicts)

    return {
        "provider_name": provider.name,
        "model_name": provider.model_name,
        "raw": {
            "citizen": {k: v for k, v in raw_citizen.items() if k != "passport_number"},
            "complaint": raw_complaint,
            "classification": raw_class,
            "region": raw_region,
            "district": raw_district,
        },
        "citizen_extracted": raw_citizen,
        "complaint_extracted": raw_complaint,
        "validated": validated,
    }
