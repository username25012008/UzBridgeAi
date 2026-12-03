#!/usr/bin/env python3
"""Local Asterisk AGI. One process handles one channel."""
import configparser
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from incident_place import describes_incident, incident_place, place_reply

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.spoken_identity import birth_date, digit_groups, passport_number, passport_series

IDENTITY_PROMPTS = {
    "full_name": "Ismingiz va familiyangizni ayting.",
    "passport": "Pasport seriyasidagi ikki harfni ayting.",
    "birth_date": "Tug‘ilgan kun, oy va yilni ayting. Masalan, yettinchi aprel, ikki ming uch.",
}


class Hangup(Exception):
    pass


def agi(command):
    print(command, flush=True)
    answer = sys.stdin.readline()
    if not answer or answer.startswith("HANGUP"):
        raise Hangup
    match = re.match(r"200 result=(-?\d+)", answer)
    if not match:
        raise RuntimeError("Asterisk command failed: " + command.split()[0])
    result = int(match[1])
    if result < 0:
        raise Hangup
    return result


def request(base, path, body, content_type="application/json", token=None, timeout=90):
    headers = {"Content-Type": content_type}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    req = Request(base.rstrip("/") + path, data, headers)
    with urlopen(req, timeout=timeout) as response:
        return response.read()


def recognize(base, path, field=None):
    if not path.exists() or path.stat().st_size <= 44:
        return ""
    boundary = uuid4().hex
    header = f'--{boundary}\r\nContent-Disposition: form-data; name="audio"; filename="turn.wav"\r\nContent-Type: audio/wav\r\n\r\n'
    if field:
        header = f'--{boundary}\r\nContent-Disposition: form-data; name="field"\r\n\r\n{field}\r\n' + header
    data = header.encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    result = json.loads(request(base, "/api/stt", data, "multipart/form-data; boundary=" + boundary))
    return (result.get("normalized_text") or result["recognized_text"]).strip()


def speak(base, directory, text, digits=""):
    audio = request(base, "/api/tts", {"text": text})
    output = directory / "reply.wav"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", "pipe:0",
                    "-ar", "8000", "-ac", "1", "-c:a", "pcm_s16le", str(output)],
                   input=audio, check=True, timeout=30)
    return agi(f'STREAM FILE "{output.with_suffix("")}" "{digits}"')


def record_input(voice, directory, max_ms, digits, field=None):
    path = directory / "turn.wav"
    path.unlink(missing_ok=True)
    try:
        silence = 4 if field else 2
        digit = agi(f'RECORD FILE "{path.with_suffix("")}" wav "{digits}" {max_ms} 0 s={silence}')
    except Hangup:
        if path.exists() and path.stat().st_size > 44:
            last = recognize(voice, path, field)
            if last:
                return last, True, 0
        raise
    if digit and chr(digit) in digits and digit != ord("#"):
        return "", False, digit
    return recognize(voice, path, field), False, digit


def record_and_recognize(voice, directory, max_ms=30000, field=None):
    text, ended, _ = record_input(voice, directory, max_ms, "#", field)
    return text, ended


def spoken_choice(text):
    words = re.findall(r"[a-z]+", re.sub(r"[’‘ʻʼ']", "", text.casefold()))
    if any(w in ("yoq", "yoqman", "qoniqmadim", "emas", "emasman") for w in words):
        return "no"
    if any(w in ("ha", "xa", "qoniqdim", "roziman") for w in words):
        return "yes"
    return ""


def ask_rag(voice, text, *, include_cases=True):
    payload = {"text": text[:4000]}
    if not include_cases:
        payload["include_cases"] = False
    try:
        return json.loads(request(voice, "/api/ask", payload))["response"]
    except (OSError, ValueError, KeyError):
        return "Hozir ma’lumot bazasidan javob olib bo‘lmadi."


def collect_place(voice, directory, text, ended):
    place = incident_place(text)
    if place or ended:
        return place, ended
    try:
        speak(voice, directory, "Bu voqea qayerda yuz berdi? Tuman, manzil, do‘kon yoki sayt nomini ayting.")
        answer, ended = record_and_recognize(voice, directory, 15000)
        return place_reply(answer), ended
    except Hangup:
        return "", True
    except (OSError, subprocess.SubprocessError):
        print("UzBridge location prompt unavailable", file=sys.stderr)
        return "", ended


def has_appeal_content(text):
    words = re.sub(r"[^\w\s]+", "", text.casefold()).strip()
    return len(words) >= 5 and not re.fullmatch(
        r"(?:(?:assalomu alaykum|salom)\s*)?(?:men(?:da)?\s+)?"
        r"(?:murojaat(?:im|ni|imni)?|shikoyat(?:im|ni|imni)?|ariza(?:m|ni|mni)?)"
        r"(?:\s+(?:bor|bor edi|qilmoqchiman|aytmoqchiman|qoldirmoqchiman|bermoqchiman))?", words
    ) and words not in {"salom", "assalomu alaykum"}


def consultation(voice, directory):
    speak(voice, directory, "Assalomu alaykum. Nima bo‘ldi? Savolingizni ayting.")
    question, ended = record_and_recognize(voice, directory)
    previous = ""
    description = ""
    place = None
    while question and not ended:
        location_only = incident_place(question)
        if location_only and location_only.casefold() == question.strip(" .,!?").casefold() and description:
            place = location_only
            question = ""
        follow_up = bool(previous and (not question or re.match(
            r"^(?:u(?:ni|nga)?\b|unda\b|qancha\b|necha\b|qachon\b|kimga\b|muddati\b|"
            r"almashtir|ta.mir|huquq|majburiyat|sotuvchi\b|chek|pulim|agar\b|qanday\b|"
            r"ekran|zaryad|ishlama|buzuq|nosoz|yonmay|yoqilmay)",
            question.strip(), re.I)))
        if not follow_up:
            place = None
            description = ""
        query = (previous + " " + question).strip() if follow_up else question
        if describes_incident(query):
            description = query
            place = incident_place(query) or place
        previous = query[:3000]
        speak(voice, directory, ask_rag(voice, query))
        digit = speak(voice, directory, "Murojaat qoldirmoqchi bo‘lsangiz, ikkini bosing. "
                     "Suhbatni tugatish uchun qo‘yish tugmasini bosing.", "2")
        if digit != ord("2"):
            question, ended, digit = record_input(voice, directory, 30000, "#2")
        if digit == ord("2"):
            return description, place


def identity_answer(voice, directory, prompt, field=None):
    speak(voice, directory, prompt)
    text, ended, _ = record_input(voice, directory, 25000, "", field)
    if ended:
        raise Hangup
    return text


def collect_passport(voice, directory):
    value = identity_answer(voice, directory, IDENTITY_PROMPTS["passport"], "passport_series")
    complete = passport_number(value)
    if complete:
        return complete
    series = passport_series(value)
    number = ""
    if not series:
        # Retain digits when only the initial A (or no series) was heard.
        number = digit_groups(re.sub(r"^a[ .,\-]+", "", value, flags=re.I))
        if not re.fullmatch(r"[0-9]{7,8}", number):
            number = ""
        repeated = identity_answer(voice, directory, "Seriyadagi ikki harfni yana bir marta ayting.", "passport_series")
        complete = passport_number(repeated)
        if complete:
            return complete
        series = passport_series(repeated)
    if not series:
        return ""
    for attempt in range(2):
        if not number:
            prompt = "Endi pasport raqamini ayting." if attempt == 0 else "Raqamlarni sekinroq, birma-bir ayting."
            number = identity_answer(voice, directory, prompt, "passport_number")
        complete = passport_number(series + " " + number)
        if complete:
            return complete
        number = ""
    return ""


def appeal(cfg, phone, directory, description="", place=None):
    voice, portal = cfg["voice_url"], cfg["portal_url"]
    token = json.loads(request(portal, "/api/v1/auth/login", {
        "username": cfg["user"], "password": cfg["password"]}))["access_token"]
    identity = {}
    fields = list(IDENTITY_PROMPTS)
    for attempt in range(3):
        for key in fields:
            if key == "passport":
                value = collect_passport(voice, directory)
            elif key == "birth_date":
                value = birth_date(identity_answer(voice, directory, IDENTITY_PROMPTS[key], key))
            else:
                value = identity_answer(voice, directory, IDENTITY_PROMPTS[key])
            identity[key] = value
        fields = [key for key, value in identity.items() if not value]
        if not fields:
            try:
                request(portal, "/api/v1/ai/call/verify", identity, token=token)
                break
            except HTTPError as exc:
                if exc.code != 422:
                    raise
                fields = list(IDENTITY_PROMPTS)
        if attempt < 2:
            speak(voice, directory, "Ma’lumotni tekshirish uchun qayta ayting.")
    else:
        speak(voice, directory, "Ma’lumotlar mos kelmadi. Murojaat ro‘yxatga olinmadi.")
        return

    text, ended = description, False
    if not text:
        speak(voice, directory, "Ma’lumotlar tasdiqlandi. Ro‘yxatga olish uchun murojaatingiz mazmunini ayting.")
        text, ended = record_and_recognize(voice, directory, 60000)
        if not ended and not has_appeal_content(text):
            speak(voice, directory, "Nima yuz berdi? Murojaatingiz mazmunini ayting.")
            text, ended = record_and_recognize(voice, directory, 60000)
    if not has_appeal_content(text):
        if not ended:
            speak(voice, directory, "Murojaat mazmuni eshitilmadi. Murojaat ro‘yxatga olinmadi.")
        return
    if not ended and not description:
        try:
            speak(voice, directory, ask_rag(voice, text, include_cases=False))
        except Hangup:
            ended = True
        except (OSError, subprocess.SubprocessError):
            print("UzBridge advice playback unavailable", file=sys.stderr)
    if not place:
        place, ended = collect_place(voice, directory, text, ended)
    payload = {"incident_location": place, "call_id": str(uuid4()), "caller_phone": phone, "identity": identity, "transcript": text}
    # Preserve a verified submission across a portal outage, with the same retry key.
    with tempfile.NamedTemporaryFile(mode="w", dir=cfg["pending_dir"], suffix=".json",
                                     encoding="utf-8", delete=False) as pending:
        json.dump(payload, pending, ensure_ascii=False)
    try:
        receipt = json.loads(request(portal, "/api/v1/ai/call/verified-intake", payload, token=token))
    except HTTPError as exc:
        if exc.code == 409:
            Path(pending.name).unlink(missing_ok=True)
            if not ended:
                speak(voice, directory, "Ma’lumotlar mavjud yozuvga mos kelmadi. Murojaat ro‘yxatga olinmadi. Operatorga murojaat qiling.")
            return
        if 400 <= exc.code < 500 and exc.code not in (401, 429):
            Path(pending.name).unlink(missing_ok=True)
        raise
    Path(pending.name).unlink()
    if ended:
        return
    speak(voice, directory, "Murojaatingiz qabul qilindi. Raqami " + receipt["complaint_number"] + ".")
    for _ in range(2):
        speak(voice, directory, "Javobdan qoniqdingizmi? Ha yoki yo‘q deb ayting.")
        value, ended = record_and_recognize(voice, directory, 7000)
        if ended:
            return
        answer = spoken_choice(value)
        if answer == "yes":
            speak(voice, directory, "Rahmat. Xayr, salomat bo‘ling.")
            return
        if answer == "no":
            break
    digit = speak(voice, directory, "Operator bilan bog‘lanish uchun birni bosing. Suhbatni tugatish uchun qo‘yish tugmasini bosing.", "1")
    if (digit or agi("WAIT FOR DIGIT 12000")) == 49:
        call_path = "/api/v1/calls/" + payload["call_id"]
        try:
            request(portal, call_path + "/handoff", {"reason": "Fuqaro javobdan qoniqmadi va operatorni tanladi."},
                    token=token, timeout=3)
        except OSError:
            print("UzBridge operator panel notification unavailable", file=sys.stderr)
        try:
            agi("EXEC Dial " + cfg.get("operator_channel", "PJSIP/1001") + ",25")
        finally:
            try:
                request(portal, call_path + "/end", {}, token=token, timeout=3)
            except OSError:
                print("UzBridge operator panel end notification unavailable", file=sys.stderr)
        speak(voice, directory, "Operator hozir javob bera olmadi. Murojaatingiz saqlandi.")


def run(cfg, phone):
    voice = cfg["voice_url"]
    with tempfile.TemporaryDirectory(prefix="uzbridge-") as tmp:
        directory = Path(tmp)
        try:
            agi("ANSWER")
            digit = speak(voice, directory, "Assalomu alaykum! Maslahat uchun birni, murojaat qoldirish uchun ikkini bosing.", "12")
            choice = digit or agi("WAIT FOR DIGIT 10000")
            if choice not in (49, 50):
                return
            draft = ("", None)
            if choice == 49:
                draft = consultation(voice, directory)
                if draft is None:
                    return
            if re.fullmatch(r"\+?[0-9]{2,18}", phone):
                appeal(cfg, phone, directory, *draft)
            else:
                speak(voice, directory, "Telefon raqamingiz aniqlanmadi. Operatorga murojaat qiling.")
        except Hangup:
            pass
        except (OSError, ValueError, KeyError, URLError) as exc:
            print("UzBridge service failure: " + type(exc).__name__, file=sys.stderr)
            try:
                speak(voice, directory, "Xizmatda vaqtincha uzilish bor. Iltimos, keyinroq qayta bog‘laning.")
            except (OSError, Hangup):
                pass


if __name__ == "__main__":
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    env = {}
    for line in sys.stdin:
        if not line.strip():
            break
        key, _, value = line.partition(":")
        env[key] = value.strip()
    config = configparser.ConfigParser(interpolation=None)
    config.read(os.getenv("UZBRIDGE_AGI_CONFIG", "/etc/asterisk/uzbridge.ini"))
    run(config["bridge"], env.get("agi_callerid", ""))
