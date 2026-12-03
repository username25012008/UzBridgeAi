"""Small local RAG pipeline for Uzbek consumer-rights questions."""
import json
import re

from hybrid_retrieval import BASE_DIR, LAWS_PATH, MAX_QUERY_CHARS, UzbekLegalRAG as HybridRetrieval
from passport_standard import format_answer
from spoken_identity import passport_number


# Map common call transcripts to the legal terms used in the topic index.
def topic_text(text):
    text = re.sub(r"['‘’ʻʼ`]", "", text.casefold())
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\b(?:buz[ui][qk]|nosoz|brak|nuqsonli|yaroqsiz)\b(?!\s+emas)", "nuqson", text)
    text = re.sub(r"\b(?:ishlamadi|ishlamaydi|ishlamayapti|ishlamayabdi)\b", "ishlamaydi", text)
    text = re.sub(r"\b(?:buzu[lqk]?(?:ib|p)|buzib) (?:chiq|ciq|chik)\w*\b", "nuqson", text)
    text = re.sub(r"\b(?:zaryad olmay\w*|(?:ekran\w* )?yonmay\w*|yoqilmay\w*)\b", "ishlamaydi", text)
    text = re.sub(r"\b(?:tilifon|telephon|telifon|smartfon)", "telefon", text)
    return text


def documented_answer(question, normalized, doc, include_cases):
    sources = [{"law": doc["law_number"], "article": doc["article"], "url": doc["source"]}]
    response = doc["text"]
    for case in (doc.get("cases", []) if include_cases else ()):
        if any(re.search(r"\b" + re.escape(term), normalized) for term in case["terms"]):
            response += " " + case["text"]
            sources.append({"law": "Raqobat qo‘mitasi", "article": "Amaliy holat", "url": case["source"]})
            break
    return {"complaint": question, "response": response, "sources": sources}


class UzbekLegalRAG(HybridRetrieval):
    def __init__(self):
        docs = json.loads(LAWS_PATH.read_text(encoding="utf-8"))
        docs.extend(json.loads((BASE_DIR / "data/raqobat_uz.json").read_text(encoding="utf-8")))
        super().__init__(docs)
        self.topic_patterns = [
            (doc, [[re.compile(r"\b" + re.escape(topic_text(term))) for term in group]
                   for group in doc["topics"]])
            for doc in self.docs if doc.get("topics")
        ]

    def answer(self, complaint_text: str, *, include_cases: bool = True) -> dict:
        complaint_text = complaint_text.strip()
        if not complaint_text:
            raise ValueError("Question cannot be empty")
        if len(complaint_text) > MAX_QUERY_CHARS:
            raise ValueError(f"Question is too long (max {MAX_QUERY_CHARS} characters)")
        answer = format_answer(complaint_text, passport_number(complaint_text[:200]) if len(complaint_text) <= 200 else "")
        if answer:
            return answer
        normalized = topic_text(complaint_text)
        venue = r"(?:malika|chorsu|texnomart)(?:da|dan| bozori(?:da|dan))?"
        purchase = r"(?:men )?(?:telefon|smartfon)(?:ni)? (?:sotib )?oldim"
        if re.fullmatch(rf"(?:men )?{venue}|(?:{venue} )?{purchase}(?: {venue})?", normalized):
            return {"complaint": complaint_text, "sources": [],
                    "response": "Xarid bilan qanday muammo yuz berdi? Tovar yoki xizmatda nimadan norozi ekaningizni ayting."}
        matches = []
        for doc, groups in self.topic_patterns:
            score = max((len(group) for group in groups
                         if all(pattern.search(normalized) for pattern in group)), default=0)
            if score:
                matches.append((score, doc))
        if matches:
            best = max(score for score, _ in matches)
            strongest = [doc for score, doc in matches if score == best]
            referrals = [doc for _, doc in matches if doc.get("kind") == "referral"]
            if referrals and len({doc["id"] for _, doc in matches}) > 1:
                return {"complaint": complaint_text, "sources": [],
                        "response": "Savolda bir nechta masala bor. Avval qaysi masala bo‘yicha maslahat kerak?"}
            if len(strongest) > 1:
                # Specialized remedies outrank the general defective-goods overview.
                specific = [doc for doc in strongest if doc["id"] != "UZ-221-13"]
                if len(specific) == 1:
                    strongest = specific
            if len(strongest) == 1:
                doc = strongest[0]
                return documented_answer(complaint_text, normalized, doc, include_cases)
        retrieval = self.retrieve(complaint_text)
        if retrieval["routing_reason"] == "UTILITY_POWER_OUTAGE":
            return {"complaint": complaint_text, "sources": [],
                    "response": "Elektr uzilishi bo‘yicha hududiy elektr ta’minoti xizmatiga murojaat qiling."}
        sources = retrieval["retrieved_passages"]
        # A market or store name alone supplies no evidence of anticompetitive conduct.
        if not re.search(r"\b(?:raqobat|kartel|monopol|til biriktir|ustun mavqe|narx\w* .{0,25}kelish)", normalized):
            sources = [doc for doc in sources if doc["id"] not in {"RQ-19", "RQ-UNFAIR", "RQ-SCOPE"}]
        sources = [s for s in sources if s.get("vector_score", 0) >= 0.49
                   or (s.get("lexical_score", 0) >= 3 and s.get("vector_score", 0) >= 0.35)]
        if not sources:
            return {"complaint": complaint_text, "response": "Bu masala bo‘yicha bazada aniq javob topilmadi. Qaysi tashkilot yoki xizmat bilan muammo bo‘ldi va nima yuz berdi?", "sources": []}

        if sources[0].get("kind") == "referral":
            doc = sources[0]
            if len(sources) == 1:
                return documented_answer(complaint_text, normalized, doc, include_cases)
            return {"complaint": complaint_text, "sources": [],
                    "response": "Qaysi idora vakolatli ekanini aniqlash uchun masalani batafsilroq ayting."}
        return documented_answer(complaint_text, normalized, sources[0], include_cases)
