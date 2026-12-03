"""Retrieval-only RAG for UzBridge AI. No LLM generation is performed here."""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from threading import RLock
from pathlib import Path
from typing import Any

import faiss
import numpy as np
import ollama

BASE_DIR = Path(__file__).resolve().parent
LAWS_PATH = Path(os.getenv("LAWS_PATH", BASE_DIR / "data" / "laws_uz.json"))
INDEX_PATH = Path(os.getenv("INDEX_PATH", BASE_DIR / "data" / "laws_uz.index"))
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3")
TOP_K = max(1, int(os.getenv("RAG_TOP_K", "5")))
MIN_VECTOR_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.30"))
MAX_QUERY_CHARS = 4000

# Routing is deliberately conservative. It is a triage hint, not a legal decision.
IN_SCOPE_TERMS = {
    "iste'molchi", "istemolchi", "iste'molchilar", "tovar", "mahsulot", "sotuvchi",
    "do'kon", "magazin", "kafolat", "nuqson", "sifatsiz", "qaytarish", "pulimni",
    "almashtirish", "xizmat", "reklama", "onlayn savdo", "elektron tijorat", "raqobat",
    "потребител", "потребител", "товар", "магазин", "продавец", "гарантия", "брак",
    "некачествен", "вернуть деньги", "возврат", "обмен", "реклама", "интернет-магазин",
}
OUT_SCOPE_TERMS = {
    "паспорт", "прописка", "дтп", "авария", "уголов", "развод", "алименты",
    "ишга жойлаш", "пенсия", "паспорт", "йўл ҳаракати", "жиноят",
}

# Clear service-outage phrases. These are routing signals, not legal conclusions.
# Include common Uzbek Latin/Cyrillic and Russian speech-to-text variants.
UTILITY_OUTAGE_PHRASES = {
    "свет очиб колди", "свет учиб колди", "свет учди", "свет йук",
    "электр учиб колди", "электр токи учди", "электр йук", "ток йук",
    "уйда свет йук", "электр таъминоти йук", "электр таъминотида узилиш",
    "svet ochib qoldi", "svet o'chib qoldi", "svet uchib qoldi",
    "svet yo'q", "svet yoq", "elektr yo'q", "elektr toki yo'q",
    "elektr toki uzildi", "elektr ta'minoti uzildi", "uyda svet yo'q",
    "отключили свет", "свет отключили", "нет света", "света нет",
    "пропало электричество", "отключение электричества", "нет электричества",
    "электричество отключили", "электроснабжение прервано",
}
UTILITY_OUTAGE_REPLY = (
    "Бу масала электр таъминоти хизматига тегишли. "
    "Илтимос, электр таъминоти ташкилотига мурожаат қилинг."
)


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().replace("ё", "е")
    text = text.replace("ў", "у").replace("ғ", "г").replace("қ", "к")
    return re.sub(r"[^\w]+", " ", text, flags=re.UNICODE).strip()


def _tokens(text: str) -> list[str]:
    # Keep meaningful numbers (law/article numbers), discard one-character noise.
    return [t for t in _normalise(text).split() if len(t) > 1]


class UzbekLegalRAG:
    """Hybrid retrieval (FAISS vectors + BM25-like lexical ranking)."""

    def __init__(self, raw) -> None:
        if not isinstance(raw, list) or not raw:
            raise ValueError(f"Law corpus is empty or invalid: {LAWS_PATH}")
        self.docs = [self._normalise_doc(d, i) for i, d in enumerate(raw)]
        self.fingerprint = hashlib.sha256(
            json.dumps(self.docs, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        self.meta_path = INDEX_PATH.with_suffix(INDEX_PATH.suffix + ".json")
        self.index_lock = RLock()
        self.index = None
        self.lexical_docs = [set(_tokens(self._searchable_text(d))) for d in self.docs]
        self.avg_doc_len = max(1.0, sum(map(len, self.lexical_docs)) / len(self.lexical_docs))
        self.doc_freq: dict[str, int] = {}
        for tokens in self.lexical_docs:
            for token in tokens:
                self.doc_freq[token] = self.doc_freq.get(token, 0) + 1

    @staticmethod
    def _normalise_doc(doc: dict[str, Any], i: int) -> dict[str, Any]:
        if not isinstance(doc, dict) or not doc.get("text"):
            raise ValueError(f"Invalid corpus item at index {i}: text is required")
        item = dict(doc)
        item.setdefault("id", f"doc-{i+1}")
        item.setdefault("law_title", "Номаълум ҳужжат")
        item.setdefault("law_number", None)
        item.setdefault("article", None)
        item.setdefault("source", None)
        item.setdefault("language", "uz")
        item.setdefault("revision_date", item.get("version_checked"))
        # Existing corpus entries are short summaries; never represent them as verified law text.
        item.setdefault("content_type", "summary")
        item.setdefault("verification_status", "unverified")
        return item

    @staticmethod
    def _searchable_text(d: dict[str, Any]) -> str:
        return " ".join(str(d.get(k) or "") for k in
                        ("law_title", "law_number", "article", "text", "keywords", "topics", "retrieval_text"))

    def _embed(self, texts: list[str]) -> np.ndarray:
        response = ollama.embed(model=EMBED_MODEL, input=texts, keep_alive=os.getenv("RAG_KEEP_ALIVE", "30m"))
        vectors = np.asarray(response["embeddings"], dtype="float32")
        if vectors.ndim != 2 or vectors.shape[0] != len(texts) or not vectors.shape[1]:
            raise RuntimeError("Ollama returned invalid embedding dimensions")
        faiss.normalize_L2(vectors)
        return vectors

    def _load_or_build_index(self):
        if INDEX_PATH.exists() and self.meta_path.exists():
            try:
                index = faiss.read_index(str(INDEX_PATH))
                meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
                if (index.ntotal == len(self.docs) and meta.get("corpus_sha256") == self.fingerprint
                        and meta.get("embedding_model") == EMBED_MODEL):
                    return index
            except Exception:
                pass
        return self._build_index()

    def _build_index(self):
        vectors = self._embed([self._searchable_text(d) for d in self.docs])
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = INDEX_PATH.with_suffix(INDEX_PATH.suffix + ".tmp")
        faiss.write_index(index, str(tmp))
        tmp.replace(INDEX_PATH)
        meta_tmp = self.meta_path.with_suffix(self.meta_path.suffix + ".tmp")
        meta_tmp.write_text(json.dumps({"corpus_sha256": self.fingerprint,
                                        "embedding_model": EMBED_MODEL}, indent=2), encoding="utf-8")
        meta_tmp.replace(self.meta_path)
        return index

    def _lexical_scores(self, query: str) -> list[float]:
        qtokens = set(_tokens(query))
        if not qtokens:
            return [0.0] * len(self.docs)
        n = len(self.docs)
        scores: list[float] = []
        k1, b = 1.5, 0.75
        for d, tokens in zip(self.docs, self.lexical_docs):
            length = len(tokens)
            score = 0.0
            for term in qtokens:
                tf = 1.0 if term in tokens else 0.0
                if not tf:
                    continue
                df = self.doc_freq.get(term, 0)
                idf = np.log(1.0 + (n - df + 0.5) / (df + 0.5))
                score += float(idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * length / self.avg_doc_len)))
            # Exact law/article identifiers receive a modest deterministic boost.
            identifier_text = _normalise(f"{d.get('law_number') or ''} {d.get('article') or ''}")
            if identifier_text and identifier_text in _normalise(query):
                score += 2.0
            scores.append(score)
        return scores

    @staticmethod
    def _rank_map(scores: list[float], reverse: bool = True) -> dict[int, int]:
        ordered = sorted(range(len(scores)), key=lambda i: scores[i], reverse=reverse)
        return {idx: rank + 1 for rank, idx in enumerate(ordered) if scores[idx] > 0}

    def classify_competence(self, query: str) -> tuple[str, float]:
        q = _normalise(query)
        # A plain power outage is a utility-service issue, not automatically a
        # consumer-protection complaint. Billing/quality disputes are handled separately.
        utility_outage = any(_normalise(phrase) in q for phrase in UTILITY_OUTAGE_PHRASES)
        consumer_dispute_markers = (
            "неправильный счет", "неправильное начисление", "ортикча тулов",
            "нотогри хисоб", "хисоб нотугри", "ошибка в счете", "счетчик",
            "счет фактура", "оплата", "тариф", "pul yech", "hisob noto'g'ri",
        )
        has_consumer_dispute = any(_normalise(term) in q for term in consumer_dispute_markers)
        if utility_outage and not has_consumer_dispute:
            return "OUT_OF_SCOPE", 0.98
        in_hits = sum(1 for term in IN_SCOPE_TERMS if _normalise(term) in q)
        out_hits = sum(1 for term in OUT_SCOPE_TERMS if _normalise(term) in q)
        if in_hits and not out_hits:
            return "IN_SCOPE", min(0.9, 0.55 + 0.1 * in_hits)
        if out_hits and not in_hits:
            return "OUT_OF_SCOPE", min(0.9, 0.55 + 0.1 * out_hits)
        return "UNKNOWN", 0.0

    def search(self, query: str, top_k: int = TOP_K) -> list[dict[str, Any]]:
        query = query.strip()
        if not query:
            raise ValueError("Question cannot be empty")
        if len(query) > MAX_QUERY_CHARS:
            raise ValueError(f"Question is too long (max {MAX_QUERY_CHARS} characters)")
        with self.index_lock:
            if self.index is None:
                self.index = self._load_or_build_index()
        vector = self._embed([query])
        if vector.shape[1] != self.index.d:
            self.index = self._build_index()
            if vector.shape[1] != self.index.d:
                raise RuntimeError("Embedding dimension changed; check the Ollama embedding model")
        k = min(max(1, top_k), self.index.ntotal)
        vector_scores, vector_ids = self.index.search(vector, k)
        v_scores = [0.0] * len(self.docs)
        v_ranks: dict[int, int] = {}
        for rank, (score, idx) in enumerate(zip(vector_scores[0], vector_ids[0]), 1):
            if 0 <= idx < len(self.docs):
                v_scores[int(idx)] = float(score)
                v_ranks[int(idx)] = rank
        lex_scores = self._lexical_scores(query)
        lex_ranks = self._rank_map(lex_scores)
        # Reciprocal Rank Fusion avoids mixing incomparable BM25 and cosine scales.
        fused = []
        for idx in range(len(self.docs)):
            score = (1 / (60 + v_ranks[idx]) if idx in v_ranks else 0) + \
                    (1 / (60 + lex_ranks[idx]) if idx in lex_ranks else 0)
            fused.append((score, idx))
        fused.sort(reverse=True)
        results = []
        for fused_score, idx in fused[:max(k, top_k)]:
            vector_score = v_scores[idx]
            lexical_score = lex_scores[idx]
            if vector_score < MIN_VECTOR_SCORE and lexical_score <= 0:
                continue
            item = dict(self.docs[idx])
            item.update({"vector_score": round(vector_score, 4),
                         "lexical_score": round(lexical_score, 4),
                         "retrieval_score": round(fused_score, 5),
                         "evidence_status": item.get("verification_status", "unverified")})
            results.append(item)
            if len(results) >= top_k:
                break
        return results

    def retrieve(self, question: str, top_k: int = TOP_K) -> dict[str, Any]:
        question = question.strip()
        if not question:
            raise ValueError("Question cannot be empty")
        competence, competence_confidence = self.classify_competence(question)
        utility_outage = any(_normalise(phrase) in _normalise(question)
                             for phrase in UTILITY_OUTAGE_PHRASES)
        # Do not retrieve unrelated legal passages for a clear utility outage.
        passages = [] if utility_outage and competence == "OUT_OF_SCOPE" else self.search(question, top_k=top_k)
        verified = [p for p in passages if p.get("verification_status") == "verified"
                    and p.get("content_type") == "official_text"]
        insufficient = len(verified) == 0
        needs_clarification = competence == "UNKNOWN" or not passages
        return {
            "question": question,
            "competence": competence,
            "competence_confidence": competence_confidence,
            "needs_clarification": needs_clarification,
            "insufficient_evidence": insufficient,
            "routing_reason": "UTILITY_POWER_OUTAGE" if utility_outage and competence == "OUT_OF_SCOPE" else None,
            "suggested_response": UTILITY_OUTAGE_REPLY if utility_outage and competence == "OUT_OF_SCOPE" else None,
            "retrieved_passages": passages,
            "answer_instruction": (
                "Use only verified official_text passages. If none exist, do not state legal rules; "
                "explain that the legal source has not yet been verified and ask for clarification or human review."
            ),
            "corpus_warning": "Current seed corpus contains summaries marked unverified; it is not authoritative legal text.",
        }

    # Backward-compatible method name: returns retrieval context, never calls a local LLM.
    def answer(self, complaint_text: str) -> dict[str, Any]:
        return self.retrieve(complaint_text)
