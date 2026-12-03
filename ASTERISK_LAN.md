# Mavjud LAN Asterisk orqali UzBridge sinovi

Asterisk LANda ishlayapti. Qo‘shilgan usul — mahalliy AGI skripti. Mavjud SIP abonentlar va ro‘yxatdan o‘tgan telefonlardan foydalaniladi. Misol raqam 1159, backend va ovoz kompyuterining misol IP manzili 192.168.1.20. O‘z manzillaringizni qo‘ying. 1159 ommaviy liniyasi bu demoga ulanmagan.

1. **Portal kompyuteri.** README_MVP_UZ.md dagidek backend paketlarini o‘rnating. PowerShellda loyiha ildizida quyidagilarni bajaring. Linuxda birinchi satr o‘rniga `export UZBRIDGE_API_HOST=0.0.0.0` ishlating.

       $env:UZBRIDGE_API_HOST="0.0.0.0"
       python start_portal.py

   Shu kompyuterda panel http://127.0.0.1:5173 da ochiladi.
2. **Ovoz kompyuteri.** voice katalogida requirements.txt paketlari va ffmpeg o‘rnatilsin. Ollama ishlasin, bge-m3 yuklangan bo‘lsin. Shu katalogdan `python -m uvicorn app:app --host 0.0.0.0 --port 8001` buyrug‘ini bajaring. STT modeli birinchi chaqiruvda yuklanishi mumkin. Oldindan voice servisining veb interfeysida qisqa yozuv bilan tekshiring.
3. **Asterisk hosti yoki konteyneri.** Shu muhitda python3 va ffmpeg kerak. Loyiha katalogini ichki tuzilishi bilan joylang. astagidir parametrini loyihadagi asterisk katalogiga yo‘naltiring va uzbridge_agi.py fayliga bajarish huquqini bering. asterisk/uzbridge.ini.example ni /etc/asterisk/uzbridge.ini qilib nusxalang. Unda portal_url, voice_url va operator parolini kiriting. Faylni Asterisk xizmati o‘qiy olsin, boshqa foydalanuvchilarga yopiq bo‘lsin. pending_dir katalogini yarating va Asterisk xizmatiga yozish huquqini bering (0700). Docker bo‘lsa konfiguratsiya, skript va pending_dir ni doimiy volume orqali ulang. Backend va voice portlariga faqat demo LANdagi zarur qurilmalardan kirishni ruxsat eting.
4. **Ichki raqam.** Ushbu loyihada raqam 1159. Boshqa PBXda bo‘sh ichki raqamni tanlang va dialplanni qayta yuklang. `app_dial` moduli va ro‘yxatdan o‘tgan operator SIP telefoni kerak.
5. **Sinov.** 1 maslahat uchun, 2 shaxs tasdiqlangach murojaat qoldirish uchun. 2 tanlanganda AGI bazadagi ism yoki familiya, pasport va tug‘ilgan sanani tekshiradi. Murojaat matni qabul qilingach portal hujjat yaratadi. Operatorga ulanish suhbat oxirida taklif qilinadi.

Joriy ishga tushirish buyruqlari va tekshiruv tartibi [START_RU.md](START_RU.md) faylida.
