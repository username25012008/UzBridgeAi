"""Common phone questions should resolve locally to the appropriate article."""
import unittest
from unittest.mock import patch

from rag_engine import UzbekLegalRAG


class Advice(unittest.TestCase):
    def test_phone_transcript_and_remedy(self):
        rag = UzbekLegalRAG()
        queries = {
            "TELEFON OLDIM BUZUQ CIQDI": "13-modda",
            "telefon oldim buzuk chiqdi": "13-modda",
            "Malika bozoridan telefon oldim, buzuq chiqdi": "13-modda",
            "Olgan telefonim zaryad olmayapti": "13-modda",
            "Telefon oldim, buzuq chiqdi. Necha kunda almashtiradi?": "14-modda",
            "Kafolatdagi telefonni necha kunda ta’mirlashadi?": "15-modda",
            "Naqd va kartada narx har xil bo‘lishi mumkinmi?": "10-modda",
        }
        with patch.object(rag, "search", side_effect=AssertionError("Known topic missed")):
            for question, article in queries.items():
                with self.subTest(question=question):
                    result = rag.answer(question)
                    self.assertEqual(result["sources"][0]["article"], article)
                    self.assertEqual(result["sources"][0]["url"], "https://lex.uz/docs/-4704")

    def test_reported_cases_match_the_product(self):
        rag = UzbekLegalRAG()
        for question, case in (("Malikada telefon oldim buzuq chiqdi", "Andijon"),
                               ("Konditsioner oldim, isitmayapti", "Navoiy"),
                               ("Televizor oldim ishlamaydi", "Xorazm")):
            result = rag.answer(question)
            self.assertIn(case, result["response"])
            self.assertIn("Chek", result["response"])
            self.assertEqual(result["sources"][0]["article"], "13-modda")
            self.assertTrue(result["sources"][1]["url"].startswith("https://raqobat.gov.uz/"))

    def test_unsupported_competition_advice(self):
        rag = UzbekLegalRAG()
        competition = [dict(doc, vector_score=0.92, lexical_score=0) for doc in rag.docs if doc["id"] in {"RQ-19", "RQ-UNFAIR", "RQ-SCOPE"}]
        with patch.object(rag, "search", return_value=competition):
            for q in ("Malikada", "Malikada telefon oldim", "Do‘konda tushunmovchilik bo‘ldi"):
                self.assertEqual(rag.answer(q)["sources"], [])
            self.assertEqual(rag.answer("Raqobatchilar narxlarni kelishib belgiladi")["sources"][0]["law"], "O‘RQ-850")

    def test_passport_guide_bypasses_legal_search(self):
        rag = UzbekLegalRAG()
        with patch.object(rag, "search", side_effect=AssertionError("Format must resolve locally")):
            for term, code in (("aadey", "AD"), ("aaa", "AA"), ("a bee", "AB"), ("a ee", "AE"), ("a eff", "AF")):
                answer = rag.answer(f"Pasport seriyasi {term} qanday kiritiladi?")
                self.assertIn(f"Seriya {code}.", answer["response"])
            self.assertIn("Seriya AF.", rag.answer("A ef bir million besh")["response"])
            result = rag.answer("Pasport seriyalari qaysilar?")
            self.assertTrue(all(code in result["response"] for code in ("AD", "AA", "AB", "AE", "AF")))

    def test_outage_bypasses_search(self):
        rag = UzbekLegalRAG()
        with patch.object(rag, "search", side_effect=AssertionError("Outage needs no law search")):
            self.assertIn("elektr ta’minoti", rag.answer("Uyda svet o‘chib qoldi")["response"])
