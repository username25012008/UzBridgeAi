"""Identify place phrases in the caller's own words, before asking for an address."""
import re

AP = "‘’ʻʼ'`"
WORD = rf"[\w{AP}-]+"
CITY = (r"Toshkent|Samarqand|Buxoro|Xiva|Urganch|Nukus|Andijon|Namangan|"
        rf"Farg[{AP}]?ona|Qarshi|Termiz|Navoiy|Jizzax|Guliston|Qo[{AP}]?qon|"
        rf"Denov|Qibray|Chirchiq|Urgut|Zangiota|Chilonzor|Yunusobod|Olmazor|Sergeli|Yakkasaroy|Shayxontohur|Mirzo Ulug[{AP}]?bek")
VENUE = rf"(?:do[{AP}]?kon|bozor|filial|savdo markaz|mahalla|ko[{AP}]?cha|tuman|viloyat|shahar|shahr|qishloq|bekat)"
PLACE = re.compile(
    rf"\b(?:{CITY})(?:da(?:gi|n)?|ga)\b"
    rf"|[«“\"]([^»”\"]{{1,80}})[»”\"]\s+{VENUE}(?:i|si)?(?:da(?:gi|n)?|ga)?\b"
    rf"|\b(?:{WORD}\s+){{1,2}}{VENUE}(?:i|si)?(?:da(?:gi|n)?|ga)?\b"
    rf"|\b(?:Malika|Chorsu|Media\s*Park|Texnomart|Korzinka|Makro|Uzum(?:\s+Market)?|Telegram|Instagram|OLX)(?:dan|da|dagi|\s+orqali)?\b"
    r"|\b(?:internet(?:dan|da)|onlayn(?=\s+(?:sotib|xarid|buyurtma)))\b"
    r"|\b(?:internet|onlayn)\s+(?:orqali|do[‘’ʻʼ'`]?konda|saytda)\b", re.I)
LEADING = re.compile(r"^(?:(?:men|biz|kecha|bugun|telefon(?:ni)?|mahsulot(?:ni)?|tovar(?:ni)?|uni|bitta|bu|shu|qaysidir|qandaydir|oddiy|voqea|hodisa|bir|o‘sha|o'sha|mahalliy)\s+)+", re.I)
HOME = re.compile(r"^\s+(?:men\s+)?(?:yashayman|yashaymiz|turaman|tug.ilganman)\b", re.I)
HOUSE = re.compile(r"^\s*,?\s*\d+[a-z]?(?:[- ]uy(?:da)?)?\b", re.I)
UNKNOWN = re.compile(r"\b(?:bilmayman|eslolmayman|eslay olmayman|ayta olmayman|noma.lum|esimda yo.q)\b", re.I)


def incident_place(text):
    explicit = re.search(r"\b(?:voqea joyi|hodisa joyi|voqea manzili)\s*[:–-]\s*([^.!?;]+)", text, re.I)
    if explicit:
        return place_reply(explicit[1])
    for clause in re.split(r"[.;!?]|,\s*(?:lekin|ammo)\s+", text):
        places = []
        for match in PLACE.finditer(clause):
            if HOME.match(clause[match.end():]):
                continue
            place = LEADING.sub("", match.group()).strip()
            if not place or re.fullmatch(rf"{VENUE}(?:i|si)?(?:da(?:gi|n)?|ga)?", place, re.I):
                continue
            house = HOUSE.match(clause[match.end():])
            places.append(place + (house.group() if house else ""))
        if not places:
            city = re.search(rf"\b(?:{CITY})\b", clause, re.I)
            if city and not re.search(r"yashayman|yashash|tug.ilgan|(?:ga|dan) bor", clause, re.I):
                places.append(city[0])
        if places:
            return ", ".join(places)[:255]
    return ""


def place_reply(text):
    text = text.strip().strip(".,!?")
    if not text or UNKNOWN.search(text) or text.casefold() in {"ha", "yo‘q", "yo'q", "yoq", "rahmat"}:
        return ""
    return text[:255]


def describes_incident(text):
    return bool(re.search(r"\b(?:oldim|oldik|olgandim|olganman|sotildi|chiqdi|ciqdi|uzildi|yo.qoldi|bermadi\w*|aldadi\w*|buzildi|sotishdi|"
                          r"yechib olishdi|qaytarishmadi|kelmadi|berishmadi|ishlamayapti)\b", text, re.I))
