"""Public passport-format knowledge shared by voice intake and both RAG services."""
import json
import re
from pathlib import Path

STANDARD = json.loads((Path(__file__).resolve().parent / "data/passport_series.json").read_text(encoding="utf-8"))
PASSPORT_SERIES = tuple(item["code"] for item in STANDARD["series"])


def _pronunciation(alias):
    # Telephone ASR may stretch vowels or separate letter names with punctuation.
    return r"[ .,\-]*".join(char + ("+" if char in "aeif" else "") for char in alias)


SERIES_PREFIXES = [(item["code"], re.compile(_pronunciation(alias), re.I))
                   for item in STANDARD["series"] for alias in sorted(item["aliases"], key=len, reverse=True)]


# More ambiguous ASR variants are allowed only before a complete document number.
NUMBER_PREFIXES = SERIES_PREFIXES + [
    (item["code"], re.compile(_pronunciation(alias), re.I))
    for item in STANDARD["series"] for alias in item.get("number_prefixes", [])
]


ISOLATED_PREFIXES = SERIES_PREFIXES + [
    (item["code"], re.compile(_pronunciation(alias), re.I))
    for item in STANDARD["series"] for alias in item.get("isolated_aliases", [])
]


def passport_series(text):
    value = re.sub(r"['’‘ʻʼ`]", "", text).strip(" .,!?")
    matches = {code for code, pattern in ISOLATED_PREFIXES if pattern.fullmatch(value)}
    return matches.pop() if len(matches) == 1 else ""


def format_answer(question, document=""):
    text = re.sub(r"['’‘ʻʼ`]", "", question.casefold()).strip(" .,!?")
    code = document[:2] if document else passport_series(text)
    if not code:
        is_format = re.search(r"\b(?:pas{1,2}port\w*|hujjat\w*)\b", text) and re.search(
            r"\b(?:seriya|format|harf|klaviatura|qanday (?:ayt|kirit|ter))", text)
        if not is_format and not re.search(r"\b(?:qaysi seriya|seriya(?:si|ni)? qanday)", text):
            return None
        mentioned = {c for c, p in SERIES_PREFIXES if re.search(r"\b(?:" + p.pattern + r")\b", text)}
        code = mentioned.pop() if len(mentioned) == 1 else ""
    if code:
        response = f"Seriya {code}."
    else:
        response = STANDARD["instruction"] + " Seriyalar: " + ", ".join(PASSPORT_SERIES) + "."
    return {"complaint": question, "response": response,
            "sources": [{"law": "UzBridge", "article": STANDARD["title"], "url": "/api/passport-series"}]}
