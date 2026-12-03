"""Exercise the actual AGI process, HTTP protocol, recordings and DTMF."""
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import threading
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def wav():
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", ""))
        w.writeframes(b"\x10\x00" * 800)
    return out.getvalue()


class Workflow(unittest.TestCase):
    def exercise(self, choice, turns, verify=True, fail=False, transfer=False, appeal_key="", verify_identity=None):
        posts, commands = [], []
        speech = iter(turns)

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                data = self.rfile.read(int(self.headers["Content-Length"]))
                body = None if self.path == "/api/stt" else json.loads(data)
                posts.append((self.path, body, self.headers.get("Authorization")))
                responses = {"/api/ask": {"response": "Sinov javobi"},
                             "/api/v1/auth/login": {"access_token": "test"},
                             "/api/v1/ai/call/verify": {"matched": verify},
                             "/api/v1/ai/call/verified-intake": {"complaint_number": "M-test"}}
                status = 200
                if self.path.endswith("/verify") and not verify:
                    status = 422
                if verify_identity and self.path.endswith("/verify"):
                    status = 200 if body == verify_identity else 422
                if fail and self.path.endswith("/verified-intake"):
                    status = 503
                self.send_response(status)
                self.end_headers()
                if self.path == "/api/stt":
                    response = json.dumps({"recognized_text": next(speech)}).encode()
                elif self.path == "/api/tts":
                    response = wav()
                else:
                    response = json.dumps(responses.get(self.path, {})).encode()
                self.wfile.write(response)

        with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
            threading.Thread(target=http.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{http.server_port}"
            config = Path(tmp, "config")
            config.write_text(f"[bridge]\nportal_url={url}\nvoice_url={url}\nuser=operator\npassword=test\npending_dir={tmp}")
            try:
                with subprocess.Popen([sys.executable, str(Path(__file__).with_name("uzbridge_agi.py"))],
                                      env={**os.environ, "UZBRIDGE_AGI_CONFIG": str(config)}, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
                    proc.stdin.write("agi_callerid: 101\n\n")
                    proc.stdin.flush()
                    records = 0
                    for cmd in proc.stdout:
                        commands.append(cmd.strip())
                        result = 0
                        if cmd.startswith("WAIT"):
                            if "10000" in cmd:
                                result = ord(choice)
                            else:
                                result = 49 if transfer else 0
                        elif appeal_key == "prompt" and cmd.startswith("STREAM") and cmd.strip().endswith('"2"'):
                            result = ord("2")
                        elif appeal_key == "record" and cmd.startswith("RECORD") and '"#2"' in cmd:
                            result = ord("2")
                        elif cmd.startswith("RECORD"):
                            records += 1
                            if records <= len(turns):
                                Path(shlex.split(cmd)[2] + ".wav").write_bytes(wav())
                            else:
                                result = -1
                        proc.stdin.write(f"200 result={result}\n")
                        proc.stdin.flush()
                    self.assertEqual(proc.wait(timeout=10), 0, proc.stderr.read())
                self.assertEqual(len(list(Path(tmp).glob("*.json"))), int(fail))
            finally:
                http.shutdown()
        return posts, commands

    profile = ["Ali Karimov", "A D bir ikki uch to‘rt besh olti yetti", "07.04.2003"]

    def test_appeal_and_transfer(self):
        posts, commands = self.exercise("2", self.profile + ["Tovar nuqsonli", "Chorsu bozorida", "Yo‘q"], transfer=True)
        intake = [p for p in posts if p[0].endswith("/verified-intake")]
        self.assertEqual(len(intake), 1)
        self.assertEqual(intake[0][1]["transcript"], "Tovar nuqsonli")
        self.assertEqual(intake[0][1]["incident_location"], "Chorsu bozorida")
        prompts = [data["text"] for path, data, _ in posts if path == "/api/tts"]
        self.assertLess(prompts.index("Sinov javobi"), next(i for i, t in enumerate(prompts) if "voqea qayerda" in t))
        self.assertEqual(intake[0][2], "Bearer test")
        self.assertIn("EXEC Dial PJSIP/1001,25", commands)
        self.assertTrue(any(p[0].endswith("/handoff") for p in posts))
        self.assertTrue(any(p[0].endswith("/end") for p in posts))

    def test_satisfied(self):
        posts, commands = self.exercise("2", self.profile + ["Chilonzorda tovar nuqsonli chiqdi", "Ha"])
        self.assertFalse(any(c.startswith("EXEC Dial") for c in commands))
        self.assertTrue(any(p[0].endswith("/verified-intake") for p in posts))
        self.assertFalse(any(path == "/api/tts" and "voqea qayerda" in data["text"] for path, data, _ in posts))

    def test_appeal_intent_alone_does_not_trigger_location(self):
        problem = "Malikada telefon oldim, buzuq chiqdi"
        posts, _ = self.exercise("2", self.profile + ["Murojaatim bor", problem, "Ha"])
        self.assertEqual([data["text"] for path, data, _ in posts if path == "/api/ask"], [problem])
        self.assertFalse(any(path == "/api/tts" and "voqea qayerda" in data["text"] for path, data, _ in posts))
        receipt = next(data for path, data, _ in posts if path.endswith("/verified-intake"))
        self.assertEqual(receipt["incident_location"], "Malikada")

    def test_no_partial_appeals(self):
        for turns in (self.profile[:1], self.profile + self.profile):
            posts, _ = self.exercise("2", turns, verify=False)
            self.assertFalse(any(p[0].endswith("/verified-intake") for p in posts))

    def test_consultation(self):
        posts, _ = self.exercise("1", ["Nuqsonli tovar oldim. Almashtirish mumkinmi?", "Eslolmayman"])
        self.assertIn(("/api/ask", {"text": "Nuqsonli tovar oldim. Almashtirish mumkinmi?"}, None), posts)
        self.assertFalse(any(p[0].startswith("/api/v1/") for p in posts))
        self.assertFalse(any(p[0] == "/api/tts" and "Qo‘shimcha" in p[1]["text"] for p in posts))

    def test_location_in_description(self):
        for turns in (["Chorsu bozorida telefon oldim, buzuq chiqdi."],
                      ["Uzum Market orqali telefon oldim, buzuq chiqdi."]):
            posts, _ = self.exercise("1", turns)
            self.assertFalse(any(p[0] == "/api/tts" and "voqea qayerda" in p[1]["text"] for p in posts))
            self.assertTrue(any(p[0] == "/api/ask" for p in posts))

    def test_location_missing_in_consultation(self):
        posts, _ = self.exercise("1", ["Telefon oldim, buzuq chiqdi.", "Necha kunda almashtiradi?"])
        self.assertFalse(any(p[0] == "/api/tts" and "voqea qayerda" in p[1]["text"] for p in posts))
        queries = [p[1]["text"] for p in posts if p[0] == "/api/ask"]
        self.assertEqual(len(queries), 2)
        self.assertNotIn("Chorsuda", queries[0])
        self.assertIn("Telefon oldim", queries[1])

    def test_followup_about_the_same_purchase(self):
        posts, _ = self.exercise("1", ["Malikada telefon oldim", "Ekrani yonmayapti"])
        queries = [data["text"] for path, data, _ in posts if path == "/api/ask"]
        self.assertEqual(queries[-1], "Malikada telefon oldim Ekrani yonmayapti")
        self.assertFalse(any(path == "/api/tts" and "voqea qayerda" in data["text"] for path, data, _ in posts))

    def test_file_from_consultation(self):
        for when in ("prompt", "record"):
            with self.subTest(when=when):
                problem = "Telefon oldim, buzuq chiqdi."
                posts, _ = self.exercise("1", [problem, *self.profile, "Malikada", "Ha"], appeal_key=when)
                queries = [data["text"] for path, data, _ in posts if path == "/api/ask"]
                self.assertEqual(queries, [problem])
                prompts = [data["text"] for path, data, _ in posts if path == "/api/tts"]
                self.assertTrue(prompts[prompts.index("Sinov javobi") + 1].startswith("Murojaat qoldirmoqchi"))
                self.assertEqual(sum("voqea qayerda" in t for t in prompts), 1)
                self.assertFalse(any("mazmunini ayting" in t for t in prompts))
                paths = [path for path, _, _ in posts]
                self.assertLess(paths.index("/api/v1/ai/call/verify"), paths.index("/api/v1/ai/call/verified-intake"))
                payloads = [data for path, data, _ in posts if path.endswith("/verified-intake")]
                self.assertEqual(len(payloads), 1)
                self.assertEqual(payloads[0]["transcript"], problem)
                self.assertEqual(payloads[0]["incident_location"], "Malikada")

    def test_consultation_requires_identity_to_file(self):
        posts, _ = self.exercise("1", ["Malikada telefon oldim, buzuq chiqdi", *self.profile],
                                 verify=False, appeal_key="prompt")
        self.assertTrue(any(p[0].endswith("/verify") for p in posts))
        self.assertFalse(any(p[0].endswith("/verified-intake") for p in posts))

    def test_spoken_series_only_then_number(self):
        for spoken, code in (("Ade", "AD"), ("Ikkita a", "AA"), ("A be", "AB"), ("A e", "AE"), ("A ef", "AF")):
            with self.subTest(spoken=spoken):
                expected = {"full_name": "Rahimov", "passport": code + "1252525", "birth_date": "2003-04-07"}
                turns = ["Rahimov", spoken, "bir yuz yigirma besh yigirma besh yigirma besh",
                         "yettinchi aprel ikki ming uch", "Malikada telefon oldim", "Ha"]
                posts, commands = self.exercise("2", turns, verify_identity=expected)
                self.assertEqual([p[1] for p in posts if p[0].endswith("/verify")], [expected])
                self.assertTrue(any(p[0].endswith("/verified-intake") for p in posts))
                self.assertFalse(any("0123456789" in cmd or '"12345"' in cmd for cmd in commands))

    def test_unclear_series_keeps_spoken_number(self):
        expected = {"full_name": "Madina", "passport": "AA1000002", "birth_date": "1980-06-08"}
        turns = ["Madina", "a bir million ikki", "ikkita a", "sakkizinchi iyun bir ming to‘qqiz yuz saksoninchi yil",
                 "Malikada telefon oldim", "Ha"]
        posts, _ = self.exercise("2", turns, verify_identity=expected)
        self.assertEqual([p[1] for p in posts if p[0].endswith("/verify")], [expected])

    def test_repeat_unreadable_number_by_voice(self):
        turns = ["Rahimov", "A de", "tushunarsiz", "bir yuz yigirma besh yigirma besh yigirma besh",
                 "yettinchi aprel ikki ming uch", "Malikada telefon oldim", "Ha"]
        posts, _ = self.exercise("2", turns)
        identity = next(p[1] for p in posts if p[0].endswith("/verify"))
        self.assertEqual(identity["passport"], "AD1252525")
        prompts = [p[1]["text"] for p in posts if p[0] == "/api/tts"]
        self.assertFalse(any("klaviatura" in p or "tering" in p for p in prompts))

    def test_portal_unavailable(self):
        self.exercise("2", self.profile + ["Gaz balloni kelmadi"], fail=True)


if __name__ == "__main__":
    unittest.main()
