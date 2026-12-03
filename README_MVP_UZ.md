# UzBridge AI · MVP v1

**Joriy holat.** Asterisk LANda ishlayapti. 1159 raqamida maslahat olish va tasdiqlangan murojaatni portalga yuborish mumkin. Hozirgi ishga tushirish va 1159 sinovi [START_RU.md](START_RU.md) faylida. LAN yo‘riqnomasi: [ASTERISK_LAN.md](ASTERISK_LAN.md). Quyidagi softfon usuli qo‘lda sinash uchun muqobil variant.

Operator nazoratidagi bitta SIP liniyasi uchun demo. Softfon abonent ovozini bridge’ga beradi. Whisper o‘zbekcha transkript oladi, RAG mahalliy korpusdan savolga mos javobni tanlaydi va TTS javobni abonentga eshittiradi. Operator seansni yakunlaganda portal shaxsi tekshirilgan murojaatni saqlaydi va PDF yaratadi. Tashqi idoraga jo‘natish alohida tasdiqlash jarayonidan o‘tadi.

## 1. Operator paneli (Windows yoki Linux)
Arxivni oching. Python 3.11 yoki 3.12 virtual muhitida loyiha ildizidan bajaring:

```sh
python -m pip install -r backend/requirements.txt
python start_portal.py
```

http://127.0.0.1:5173 da demo operator hisobi bilan kiring: `operator` / `Operator123!`. Backend 8000-portda ishlaydi. Standart demo SQLite bazasini birinchi ishga tushishda yaratadi. Panelning tayyor dist nusxasi bor.

## 2. Ovozsiz tekshiruv
Ikkinchi terminalda (Linux) sinov raqami va matnni yuboring:

```sh
export PORTAL_PASSWORD='Operator123!'
python voice/intake.py +998900000001 "Do‘kondan olgan telefonim ishlamayapti, almashtirishlarini so‘rayman."
```

Windows PowerShell uchun birinchi buyruq: `$env:PORTAL_PASSWORD='Operator123!'`. Chiqqan murojaat raqamini paneldagi murojaatlar ro‘yxatidan toping. Dastur ism-familiya, pasport va tug‘ilgan sanani so‘raydi va bazadan tekshiradi.

## 3. SIP bilan jonli sinov (Linux, PulseAudio yoki PipeWire Pulse)
Bridge va portalni bir Linux kompyuterida ishga tushirish eng oson. Alohida Linux kompyuterida bridge ishlatsa, backendni portal kompyuterida backend/ papkasidan `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000` orqali ishga tushiring (launcherdagi API bilan bir vaqtda ishlatmang). Ichki sahifalarni yangilash uchun panelni START_RU.md dagi server orqali oching. Bridge terminalida PORTAL_URL ni portal kompyuterining LAN manziliga sozlang.

Ollama, ffmpeg, espeak-ng va pulseaudio-utils kerak. SIP akkaunti softfonda ro‘yxatdan o‘tgan bo‘lsin. Alohida ovoz muhiti terminalida:

```sh
cd voice
python -m pip install -r requirements.txt
ollama pull bge-m3
pactl list short sinks
```

Quyidagi virtual qurilmalar bo‘lmasa, ularni yarating:

```sh
pactl load-module module-null-sink sink_name=ai_in
pactl load-module module-null-sink sink_name=ai_out
```

Softfon karnayi sifatida ai_in, mikrofoni sifatida ai_out.monitor ni tanlang. Ollama xizmati ishlasin. Birinchi STT chaqiruvida Whisper modeli yuklanadi. Ovoz mahalliy Ovoz TTS modelida sintez qilinadi. Unga Node.js kerak. Agar sintez ishlamasa, servis avval tarmoqdagi Edge TTS, keyin mahalliy espeak-ng orqali ovoz beradi.

```sh
export PORTAL_PASSWORD='Operator123!'
python sip_voice_bridge.py --phone +998900000001
```

Har qo‘ng‘iroqda --phone ga aynan shu abonent raqamini kiriting. Qo‘ng‘iroqni softfonda qabul qiling. Oxirgi gap tanilib, javob eshitilgach, suhbatni tugating va bridge terminalida Ctrl+C ni bir marta bosing. Murojaat raqami chiqishini kuting. Keyingi qo‘ng‘iroq uchun yangi seans boshlang. Telefonni qo‘yishning o‘zi PulseAudio oqimini yopmaydi. Yuborish tasdiqlanmasa, bridge transkript fayli manzilini chiqaradi. Qayta yuborishdan oldin panelda murojaat yaratilganini tekshiring.

voice/docs/llm_v5_reference ichida v5 namunalari joylashgan. Faol huquqiy savol-javob prompti voice/rag_engine.py da. Portalning standart tasniflash rejimi demo. Jonli SIP raqami, Asterisk va davlat tizimlariga ulanish rekvizitlari paketga kirmaydi.
