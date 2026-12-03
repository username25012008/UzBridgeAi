from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    ComplaintCategory,
    ComplaintSubcategory,
    District,
    Mahalla,
    Organization,
    OrganizationCategoryAssignment,
    OrganizationDepartment,
    Region,
    RoutingRule,
    SystemPolicy,
)

OFFICIAL_CATEGORIES = [
    {
        "code": "CAT_JKH",
        "name_ru": "ЖКХ, строительство и транспорт",
        "name_uz": "Kommunal xo‘jalik, qurilish va transport",
        "description": "Elektr, gaz, suv, issiqlik, boshqaruv kompaniyalari, qurilish, avtomobil va transport xizmatlari.",
        "sort_order": 1,
        "subcategories": [
            ("JKH_ELECTRICITY", "Электроснабжение", "Elektr ta’minoti"),
            ("JKH_GAS", "Газоснабжение", "Gaz ta’minoti"),
            ("JKH_WATER", "Водоснабжение и канализация", "Suv ta’minoti va kanalizatsiya"),
            ("JKH_HEATING", "Отопление и горячая вода", "Isitish va issiq suv"),
            ("JKH_MGMT_COMPANIES", "Управляющие компании", "Boshqaruv kompaniyalari"),
            ("JKH_CONSTRUCTION", "Строительные услуги", "Qurilish xizmatlari"),
            ("JKH_CAR_PURCHASE", "Покупка автомобилей", "Avtomobil xaridi"),
            ("JKH_CAR_DEALERS", "Автосалоны и поставка автомобилей", "Avtosalonlar va avtomobil yetkazib berish"),
            ("JKH_CAR_WARRANTY", "Гарантийное обслуживание автомобилей", "Avtomobillarga kafolatli xizmat"),
            ("JKH_TRANSPORT", "Пассажирские и другие транспортные услуги", "Yo‘lovchi va boshqa transport xizmatlari"),
        ],
    },
    {
        "code": "CAT_TRADE",
        "name_ru": "Торговля, общественное питание и туризм",
        "name_uz": "Savdo, umumiy ovqatlanish va turizm",
        "description": "Chakana va elektron savdo, nuqsonli yoki muddati o‘tgan tovarlar, umumiy ovqatlanish va turizm.",
        "sort_order": 2,
        "subcategories": [
            ("TRADE_DEFECTIVE", "Некачественные товары", "Sifatsiz tovarlar"),
            ("TRADE_EXPIRED", "Продажа просроченных товаров", "Muddati o‘tgan mahsulotlarni sotish"),
            ("TRADE_RETURN", "Возврат и обмен товаров", "Tovarlarni qaytarish va almashtirish"),
            ("TRADE_DECEPTION", "Обман покупателей", "Xaridorlarni aldash"),
            ("TRADE_PRICING", "Неправильные цены", "Noto‘g‘ri narxlar"),
            ("TRADE_CATERING", "Рестораны и кафе", "Restoran va kafelar"),
            ("TRADE_TOURISM", "Гостиницы и туристические услуги", "Mehmonxonalar va turizm xizmatlari"),
        ],
    },
    {
        "code": "CAT_FIN_SOC",
        "name_ru": "Социальные и финансовые услуги, связь",
        "name_uz": "Ijtimoiy va moliyaviy xizmatlar, aloqa",
        "description": "Bank, kredit, sug‘urta, mobil aloqa, internet, tibbiyot, ta’lim va lizing xizmatlari.",
        "sort_order": 3,
        "subcategories": [
            ("FIN_BANKING", "Банковские услуги", "Bank xizmatlari"),
            ("FIN_CREDITS", "Кредиты и платежи", "Kreditlar va to‘lovlar"),
            ("FIN_INSURANCE", "Страхование", "Sug‘urta"),
            ("SOC_MOBILE", "Мобильная связь", "Mobil aloqa"),
            ("SOC_INTERNET", "Интернет-провайдеры", "Internet-provayderlar"),
            ("SOC_MEDICAL", "Медицинские услуги", "Tibbiy xizmatlar"),
            ("SOC_EDUCATION", "Образовательные услуги", "Ta’lim xizmatlari"),
            ("FIN_LEASING", "Лизинг и консалтинг", "Lizing va konsalting"),
        ],
    },
    {
        "code": "CAT_ADS",
        "name_ru": "Реклама",
        "name_uz": "Reklama",
        "description": "Yolg‘on, chalg‘ituvchi, noto‘g‘ri va nohalol reklama qonunbuzarliklari.",
        "sort_order": 4,
        "subcategories": [
            ("ADS_FALSE", "Ложная реклама", "Yolg‘on reklama"),
            ("ADS_UNRELIABLE", "Недостоверная информация", "Ishonchsiz ma’lumot"),
            ("ADS_MISLEADING", "Вводящая в заблуждение реклама", "Chalg‘ituvchi reklama"),
            ("ADS_VIOLATIONS", "Нарушения требований к рекламе", "Reklama talablarini buzish"),
            ("ADS_UNFAIR", "Недобросовестная реклама", "Insofsiz reklama"),
        ],
    },
]

# Complete Uzbekistan 14-region administrative directory with districts/cities and mahallas
UZBEKISTAN_GEOGRAPHY = [
    (
        "REG_TASHKENT_CITY",
        "Toshkent shahri",
        "Город Ташкент",
        [
            ("Chilonzor tumani", "Чиланзарский район", "tuman", ["Chilonzor-1 MFY", "Qatortol MFY", "Bunyodkor MFY"]),
            ("Yunusobod tumani", "Юнусабадский район", "tuman", ["Minor MFY", "Bodomzor MFY", "Ahmad Donish MFY"]),
            ("Mirzo Ulug‘bek tumani", "Мирзо-Улугбекский район", "tuman", ["Buyuk Ipak Yo‘li MFY", "Qorasuv MFY", "Yalang‘och MFY"]),
            ("Yakkasaroy tumani", "Яккасарайский район", "tuman", ["Shota Rustaveli MFY", "Muqimiy MFY", "Rakat MFY"]),
            ("Shayxontohur tumani", "Шайхантахурский район", "tuman", ["Chorsu MFY", "Labzak MFY", "Samarqand Darvoza MFY"]),
            ("Olmazor tumani", "Алмазарский район", "tuman", ["Qoraqamish MFY", "Beruniy MFY", "Chig‘atoy MFY"]),
            ("Mirobod tumani", "Мирабадский район", "tuman", ["Oybek MFY", "Ming O‘rik MFY", "Qo‘yliq-ota MFY"]),
            ("Yashnobod tumani", "Яшнабадский район", "tuman", ["Tuzel MFY", "Ohangaron MFY", "Aviasozlar MFY"]),
            ("Uchtepa tumani", "Учтепинский район", "tuman", ["Lutfiy MFY", "Farhod MFY", "O‘rikzor MFY"]),
            ("Sergeli tumani", "Сергелийский район", "tuman", ["Sergeli-5 MFY", "Do‘stlik MFY", "Qumariq MFY"]),
            ("Bektemir tumani", "Бектемирский район", "tuman", ["Suvsoz MFY", "Rohat MFY", "Husayn Boyqaro MFY"]),
            ("Yangihayot tumani", "Янгихаётский район", "tuman", ["Choshtepa MFY", "Tashabbus MFY", "Yangi Darxon MFY"]),
        ],
    ),
    (
        "REG_TASHKENT_PROV",
        "Toshkent viloyati",
        "Ташкентская область",
        [
            ("Zangiota tumani", "Зангиатинский район", "tuman", ["Zangiota MFY", "Eshonguzar MFY", "Nazarbek MFY"]),
            ("Qibray tumani", "Кибрайский район", "tuman", ["Qibray MFY", "Salar MFY", "Baytqo‘rg‘on MFY"]),
            ("Toshkent tumani", "Ташкентский район", "tuman", ["Keles MFY", "Hasanboy MFY", "Ko‘ksaroy MFY"]),
            ("Chirchiq shahri", "Город Чирчик", "shahar", ["Troitsk MFY", "Baxmal MFY", "Iftixor MFY"]),
            ("Nurafshon shahri", "Город Нурафшан", "shahar", ["Nurafshon MFY", "Mustaqillik MFY"]),
            ("Olmaliq shahri", "Город Алмалык", "shahar", ["Metallurg MFY", "Bobur MFY"]),
            ("Angren shahri", "Город Ангрен", "shahar", ["Dukent MFY", "Yangiobod MFY"]),
            ("Yangiyo‘l tumani", "Янгиюльский район", "tuman", ["Niyozbosh MFY", "Xalqobod MFY"]),
            ("Bo‘stonliq tumani", "Бостанлыкский район", "tuman", ["G‘azalkent MFY", "Chorvoq MFY"]),
        ],
    ),
    (
        "REG_SAMARKAND",
        "Samarqand viloyati",
        "Самаркандская область",
        [
            ("Samarqand shahri", "Город Самарканд", "shahar", ["Registon MFY", "Sartepo MFY", "So‘g‘diyona MFY"]),
            ("Kattaqo‘rg‘on shahri", "Город Каттакурган", "shahar", ["Do‘stlik MFY", "Alisher Navoiy MFY"]),
            ("Urgut tumani", "Ургутский район", "tuman", ["Urgut Markaz MFY", "Qoratepa MFY"]),
            ("Pastdarg‘om tumani", "Пастдаргомский район", "tuman", ["Juma MFY", "Charxin MFY"]),
            ("Bulung‘ur tumani", "Булунгурский район", "tuman", ["Bulung‘ur MFY", "Kildon MFY"]),
        ],
    ),
    (
        "REG_FERGANA",
        "Farg‘ona viloyati",
        "Ферганская область",
        [
            ("Farg‘ona shahri", "Город Фергана", "shahar", ["Kirguli MFY", "Al-Farg‘oniy MFY", "Qirguli MFY"]),
            ("Qo‘qon shahri", "Город Коканд", "shahar", ["O‘rda MFY", "Muqimiy MFY"]),
            ("Marg‘ilon shahri", "Город Маргилан", "shahar", ["Yodgorlik MFY", "Mustaqillik MFY"]),
            ("Quva tumani", "Кувинский район", "tuman", ["Quva MFY", "Tolmozor MFY"]),
            ("Rishton tumani", "Риштанский район", "tuman", ["Rishton MFY", "Oqqo‘rg‘on MFY"]),
        ],
    ),
    (
        "REG_ANDIJAN",
        "Andijon viloyati",
        "Андижанская область",
        [
            ("Andijon shahri", "Город Андижан", "shahar", ["Bobur MFY", "Klishe MFY", "Eski Shahar MFY"]),
            ("Asaka tumani", "Асакинский район", "tuman", ["Asaka MFY", "Niyozbotir MFY"]),
            ("Shahrixon tumani", "Шахриханский район", "tuman", ["Shahrixon MFY", "Nayman MFY"]),
            ("Xonobod shahri", "Город Ханабад", "shahar", ["Xonobod MFY", "Teyit MFY"]),
        ],
    ),
    (
        "REG_NAMANGAN",
        "Namangan viloyati",
        "Наманганская область",
        [
            ("Namangan shahri", "Город Наманган", "shahar", ["Bobur MFY", "Chorsu MFY", "Davlatobod MFY"]),
            ("Chust tumani", "Чустский район", "tuman", ["Chust MFY", "Varzik MFY"]),
            ("Kosonsoy tumani", "Касансайский район", "tuman", ["Kosonsoy MFY", "Kushon MFY"]),
            ("Pop tumani", "Папский район", "tuman", ["Pop MFY", "Chodak MFY"]),
        ],
    ),
    (
        "REG_BUKHARA",
        "Buxoro viloyati",
        "Бухарская область",
        [
            ("Buxoro shahri", "Город Бухара", "shahar", ["Labi Hovuz MFY", "Bahauddin Naqshband MFY"]),
            ("Kogon shahri", "Город Каган", "shahar", ["Kogon MFY", "Temiryo‘lchi MFY"]),
            ("G‘ijduvon tumani", "Гиждуванский район", "tuman", ["G‘ijduvon MFY", "Zarangari MFY"]),
            ("Romitan tumani", "Ромитанский район", "tuman", ["Romitan MFY", "Qizilrabot MFY"]),
        ],
    ),
    (
        "REG_KARAKALPAKSTAN",
        "Qoraqalpog‘iston Respublikasi",
        "Республика Каракалпакстан",
        [
            ("Nukus shahri", "Город Нукус", "shahar", ["Jiydeli Baysun MFY", "Qizilqum MFY", "Dustlik MFY"]),
            ("Xo‘jayli tumani", "Ходжейлийский район", "tuman", ["Xo‘jayli MFY", "Vodnik MFY"]),
            ("Qo‘ng‘irot tumani", "Кунградский район", "tuman", ["Qo‘ng‘irot MFY", "Qoraqalpog‘iston MFY"]),
            ("Beruniy tumani", "Берунийский район", "tuman", ["Beruniy MFY", "Shabboz MFY"]),
        ],
    ),
    (
        "REG_KASHKADARYA",
        "Qashqadaryo viloyati",
        "Кашкадарьинская область",
        [
            ("Qarshi shahri", "Город Карши", "shahar", ["Mustaqillik MFY", "Qarshi Markaz MFY"]),
            ("Shahrisabz shahri", "Город Шахрисабз", "shahar", ["Oqsaroy MFY", "Chorsu MFY"]),
            ("Kitob tumani", "Китабский район", "tuman", ["Kitob MFY", "Varganza MFY"]),
        ],
    ),
    (
        "REG_SURKHANDARYA",
        "Surxondaryo viloyati",
        "Сурхандарьинская область",
        [
            ("Termiz shahri", "Город Термез", "shahar", ["Alpomish MFY", "Tuproqqo‘rg‘on MFY"]),
            ("Denov tumani", "Денауский район", "tuman", ["Denov MFY", "Sina MFY"]),
            ("Sherobod tumani", "Шерабадский район", "tuman", ["Sherobod MFY", "Tallashqon MFY"]),
        ],
    ),
    (
        "REG_KHOREZM",
        "Xorazm viloyati",
        "Хорезмская область",
        [
            ("Urganch shahri", "Город Ургенч", "shahar", ["Al-Xorazmiy MFY", "Jaloliddin Manguberdi MFY"]),
            ("Xiva shahri", "Город Хива", "shahar", ["Ichan Qal’a MFY", "Dishan Qal’a MFY"]),
            ("Xazorasp tumani", "Хазараспский район", "tuman", ["Xazorasp MFY", "Pitnak MFY"]),
        ],
    ),
    (
        "REG_NAVOI",
        "Navoiy viloyati",
        "Навоийская область",
        [
            ("Navoiy shahri", "Город Навои", "shahar", ["Yoshlik MFY", "Me’mor MFY"]),
            ("Zarafshon shahri", "Город Зарафшан", "shahar", ["Zarafshon MFY", "Tinchlik MFY"]),
            ("Karmana tumani", "Карманинский район", "tuman", ["Karmana MFY", "Malikrabot MFY"]),
        ],
    ),
    (
        "REG_JIZZAKH",
        "Jizzax viloyati",
        "Джизакская область",
        [
            ("Jizzax shahri", "Город Джизак", "shahar", ["Sharof Rashidov MFY", "Zilol MFY"]),
            ("Zomin tumani", "Зааминский район", "tuman", ["Zomin MFY", "Dashtobod MFY"]),
            ("G‘allaorol tumani", "Галляаральский район", "tuman", ["G‘allaorol MFY", "Baxmalsoy MFY"]),
        ],
    ),
    (
        "REG_SIRDARYA",
        "Sirdaryo viloyati",
        "Сырдарьинская область",
        [
            ("Guliston shahri", "Город Гулистан", "shahar", ["Taraqqiyot MFY", "Bahor MFY"]),
            ("Yangiyer shahri", "Город Янгиер", "shahar", ["Yangiyer MFY", "Obod Yurt MFY"]),
            ("Sirdaryo tumani", "Сырдарьинский район", "tuman", ["Sirdaryo MFY", "Baxt MFY"]),
        ],
    ),
]


def seed_official_directories(db: Session) -> dict:
    # 1) Policies
    default_policies = [
        ("require_passport_number", "false", "Fuqarodan pasport/ID raqamini majburiy so‘rash siyosati"),
        ("data_retention_days", "365", "Shaxsiy ma’lumotlarni saqlash muddati (kun)"),
        ("ai_confidence_threshold", "0.65", "AI avtomatik tasniflash ishonch chegarasi"),
    ]
    for key, val, desc in default_policies:
        if not db.get(SystemPolicy, key):
            db.add(SystemPolicy(key=key, value=val, description=desc))

    # 2) Categories & Subcategories
    cat_by_code: dict[str, ComplaintCategory] = {}
    sub_by_code: dict[str, ComplaintSubcategory] = {}
    for cat_spec in OFFICIAL_CATEGORIES:
        cat = db.scalar(select(ComplaintCategory).where(ComplaintCategory.code == cat_spec["code"]))
        if not cat:
            cat = ComplaintCategory(
                id=str(uuid4()),
                code=cat_spec["code"],
                name_uz=cat_spec["name_uz"],
                name_ru=cat_spec["name_ru"],
                description=cat_spec["description"],
                sort_order=cat_spec["sort_order"],
                is_active=True,
            )
            db.add(cat)
            db.flush()
        cat_by_code[cat.code] = cat

        for idx, (sub_code, name_ru, name_uz) in enumerate(cat_spec["subcategories"], start=1):
            sub = db.scalar(select(ComplaintSubcategory).where(ComplaintSubcategory.code == sub_code))
            if not sub:
                sub = ComplaintSubcategory(
                    id=str(uuid4()),
                    category_id=cat.id,
                    code=sub_code,
                    name_uz=name_uz,
                    name_ru=name_ru,
                    description=f"{name_uz} ({name_ru})",
                    sort_order=idx,
                    is_active=True,
                )
                db.add(sub)
                db.flush()
            sub_by_code[sub.code] = sub

    # 3) Geography: Regions -> Districts -> Mahallas
    reg_by_code: dict[str, Region] = {}
    dist_by_name: dict[tuple[str, str], District] = {}
    mah_by_name: dict[tuple[str, str], Mahalla] = {}

    for r_idx, (r_code, r_uz, r_ru, districts) in enumerate(UZBEKISTAN_GEOGRAPHY, start=1):
        reg = db.scalar(select(Region).where(Region.code == r_code))
        if not reg:
            reg = Region(
                id=str(uuid4()),
                code=r_code,
                name_uz=r_uz,
                name_ru=r_ru,
                sort_order=r_idx,
                is_active=True,
            )
            db.add(reg)
            db.flush()
        reg_by_code[reg.code] = reg

        for d_idx, (d_uz, d_ru, d_type, mahallas) in enumerate(districts, start=1):
            dist = db.scalar(
                select(District).where(District.region_id == reg.id, District.name_uz == d_uz)
            )
            if not dist:
                dist = District(
                    id=str(uuid4()),
                    region_id=reg.id,
                    code=f"{r_code}_D{d_idx}",
                    name_uz=d_uz,
                    name_ru=d_ru,
                    district_type=d_type,
                    is_active=True,
                )
                db.add(dist)
                db.flush()
            dist_by_name[(reg.code, d_uz)] = dist

            for m_idx, m_uz in enumerate(mahallas, start=1):
                mah = db.scalar(
                    select(Mahalla).where(Mahalla.district_id == dist.id, Mahalla.name_uz == m_uz)
                )
                if not mah:
                    mah = Mahalla(
                        id=str(uuid4()),
                        district_id=dist.id,
                        code=f"{dist.code}_M{m_idx}",
                        name_uz=m_uz,
                        name_ru=m_uz,
                        is_active=True,
                    )
                    db.add(mah)
                    db.flush()
                mah_by_name[(dist.id, m_uz)] = mah

    # 4) Demo Organization Directory (clearly marked is_demo=True)
    tash_city = reg_by_code["REG_TASHKENT_CITY"]
    tash_prov = reg_by_code["REG_TASHKENT_PROV"]
    sam_prov = reg_by_code["REG_SAMARKAND"]
    zangiota = dist_by_name[("REG_TASHKENT_PROV", "Zangiota tumani")]
    chilonzor = dist_by_name[("REG_TASHKENT_CITY", "Chilonzor tumani")]

    org_specs = [
        {
            "code": "ORG_DEMO_CONSUMER_CENTER",
            "official_name": "[DEMO] Iste’molchilar huquqlarini himoya qilish markaziy boshqarmasi",
            "short_name": "[DEMO] Markaziy Iste’molchilar Boshqarmasi",
            "org_type": "Markaziy davlat organi",
            "region_id": None,
            "district_id": None,
            "address": "Toshkent shahri, Labzak ko‘chasi (Demo)",
            "phone": "+998 71 200 00 01",
            "email": "demo-center@uzbridge.local",
            "responsible_department": "Iste’molchilar murojaatlari departamenti",
            "responsible_staff": "Bo‘lim boshlig‘i (Demo)",
            "categories": ["CAT_TRADE", "CAT_ADS", "CAT_JKH", "CAT_FIN_SOC"],
        },
        {
            "code": "ORG_DEMO_ZANGIOTA_ELECTR",
            "official_name": "[DEMO] Toshkent viloyati Zangiota tumani Elektr ta’minoti korxonasi",
            "short_name": "[DEMO] Zangiota Elektr Ta’minoti",
            "org_type": "Tuman tashkiloti",
            "region_id": tash_prov.id,
            "district_id": zangiota.id,
            "address": "Zangiota tumani, Eshonguzar (Demo)",
            "phone": "+998 70 200 00 11",
            "email": "demo-zangiota-elektr@uzbridge.local",
            "responsible_department": "Tuman elektr tarmoqlari bo‘limi",
            "responsible_staff": "Dispetcherlik xizmati (Demo)",
            "categories": ["CAT_JKH"],
            "subcategories": ["JKH_ELECTRICITY"],
        },
        {
            "code": "ORG_DEMO_TASHKENT_JKH",
            "official_name": "[DEMO] Toshkent shahri Kommunal xo‘jalik va uy-joy xizmati boshqarmasi",
            "short_name": "[DEMO] Toshkent Kommunal Boshqarmasi",
            "org_type": "Shahar tashkiloti",
            "region_id": tash_city.id,
            "district_id": None,
            "address": "Toshkent shahri, Shayxontohur (Demo)",
            "phone": "+998 71 200 00 22",
            "email": "demo-tashkent-jkh@uzbridge.local",
            "responsible_department": "Kommunal murojaatlar bo‘limi",
            "responsible_staff": "Hududiy koordinator (Demo)",
            "categories": ["CAT_JKH"],
        },
        {
            "code": "ORG_DEMO_CHILONZOR_TRADE",
            "official_name": "[DEMO] Chilonzor tumani Savdo va bozorlar nazorati bo‘linmasi",
            "short_name": "[DEMO] Chilonzor Savdo Nazorati",
            "org_type": "Tuman tashkiloti",
            "region_id": tash_city.id,
            "district_id": chilonzor.id,
            "address": "Toshkent shahri, Chilonzor tumani (Demo)",
            "phone": "+998 71 200 00 33",
            "email": "demo-chilonzor-trade@uzbridge.local",
            "responsible_department": "Chakana savdo nazorati",
            "responsible_staff": "Inspektor (Demo)",
            "categories": ["CAT_TRADE"],
        },
        {
            "code": "ORG_DEMO_TELECOM_INSPECTION",
            "official_name": "[DEMO] Telekommunikatsiya va internet xizmatlari sifati bo‘yicha markaziy nazorat",
            "short_name": "[DEMO] Aloqa Sifat Nazorati",
            "org_type": "Markaziy davlat organi",
            "region_id": None,
            "district_id": None,
            "address": "Toshkent shahri, Amir Temur shoh ko‘chasi (Demo)",
            "phone": "+998 71 200 00 44",
            "email": "demo-telecom@uzbridge.local",
            "responsible_department": "Aloqa va internet xizmatlari nazorati",
            "responsible_staff": "Katta mutaxassis (Demo)",
            "categories": ["CAT_FIN_SOC"],
            "subcategories": ["SOC_MOBILE", "SOC_INTERNET"],
        },
        {
            "code": "ORG_DEMO_FIN_PROTECTION",
            "official_name": "[DEMO] Moliyaviy, bank va sug‘urta xizmatlari iste’molchilarini himoya qilish bo‘limi",
            "short_name": "[DEMO] Moliyaviy Xizmatlar Nazorati",
            "org_type": "Markaziy davlat organi",
            "region_id": None,
            "district_id": None,
            "address": "Toshkent shahri, Islom Karimov ko‘chasi (Demo)",
            "phone": "+998 71 200 00 55",
            "email": "demo-finance@uzbridge.local",
            "responsible_department": "Bank va kredit murojaatlari bo‘limi",
            "responsible_staff": "Moliya inspektori (Demo)",
            "categories": ["CAT_FIN_SOC"],
            "subcategories": ["FIN_BANKING", "FIN_CREDITS", "FIN_INSURANCE", "FIN_LEASING"],
        },
        {
            "code": "ORG_DEMO_SAMARKAND_REG",
            "official_name": "[DEMO] Samarqand viloyati Iste’molchilar huquqlarini himoya qilish boshqarmasi",
            "short_name": "[DEMO] Samarqand Hududiy Boshqarmasi",
            "org_type": "Viloyat tashkiloti",
            "region_id": sam_prov.id,
            "district_id": None,
            "address": "Samarqand shahri, Registon ko‘chasi (Demo)",
            "phone": "+998 66 200 00 66",
            "email": "demo-samarkand@uzbridge.local",
            "responsible_department": "Viloyat murojaatlari bo‘limi",
            "responsible_staff": "Viloyat vakili (Demo)",
            "categories": ["CAT_TRADE", "CAT_JKH", "CAT_ADS", "CAT_FIN_SOC"],
        },
        {
            "code": "ORG_DEMO_ADS_CONTROL",
            "official_name": "[DEMO] Reklama to‘g‘risidagi qonunchilik nazorati boshqarmasi",
            "short_name": "[DEMO] Reklama Nazorati",
            "org_type": "Markaziy davlat organi",
            "region_id": None,
            "district_id": None,
            "address": "Toshkent shahri (Demo)",
            "phone": "+998 71 200 00 77",
            "email": "demo-ads@uzbridge.local",
            "responsible_department": "Reklama monitoringi bo‘limi",
            "responsible_staff": "Ekspert (Demo)",
            "categories": ["CAT_ADS"],
        },
    ]

    org_by_code: dict[str, Organization] = {}
    for spec in org_specs:
        org = db.scalar(select(Organization).where(Organization.code == spec["code"]))
        if not org:
            org = Organization(
                id=str(uuid4()),
                code=spec["code"],
                official_name=spec["official_name"],
                short_name=spec["short_name"],
                org_type=spec["org_type"],
                region_id=spec["region_id"],
                district_id=spec["district_id"],
                address=spec["address"],
                phone=spec["phone"],
                email=spec["email"],
                responsible_department=spec["responsible_department"],
                responsible_staff=spec["responsible_staff"],
                is_active=True,
                is_demo=True,
                integration_type="NONE",
            )
            db.add(org)
            db.flush()
            db.add(
                OrganizationDepartment(
                    id=str(uuid4()),
                    organization_id=org.id,
                    name=spec["responsible_department"],
                    head_name=spec["responsible_staff"],
                    phone=spec["phone"],
                    email=spec["email"],
                )
            )
            for c_code in spec.get("categories", []):
                if c_code in cat_by_code:
                    db.add(
                        OrganizationCategoryAssignment(
                            id=str(uuid4()),
                            organization_id=org.id,
                            category_id=cat_by_code[c_code].id,
                        )
                    )
            for s_code in spec.get("subcategories", []):
                if s_code in sub_by_code:
                    sub = sub_by_code[s_code]
                    db.add(
                        OrganizationCategoryAssignment(
                            id=str(uuid4()),
                            organization_id=org.id,
                            category_id=sub.category_id,
                            subcategory_id=sub.id,
                        )
                    )
        org_by_code[org.code] = org

    # 5) Routing Rules (following exact 6-level priority rules)
    rule_specs = [
        (
            "RULE_ZANGIOTA_ELECTR",
            "Zangiota tumani Elektr ta’minoti",
            cat_by_code["CAT_JKH"].id,
            sub_by_code["JKH_ELECTRICITY"].id,
            tash_prov.id,
            zangiota.id,
            org_by_code["ORG_DEMO_ZANGIOTA_ELECTR"].id,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            10,
            "Elektr ta’minoti + Toshkent viloyati + Zangiota tumani aniq qoidasi",
        ),
        (
            "RULE_CHILONZOR_TRADE",
            "Chilonzor tumani Savdo nazorati",
            cat_by_code["CAT_TRADE"].id,
            None,
            tash_city.id,
            chilonzor.id,
            org_by_code["ORG_DEMO_CHILONZOR_TRADE"].id,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            20,
            "Savdo kategoriyasi + Toshkent shahri + Chilonzor tumani qoidasi",
        ),
        (
            "RULE_TASHKENT_JKH",
            "Toshkent shahri Kommunal xizmatlar",
            cat_by_code["CAT_JKH"].id,
            None,
            tash_city.id,
            None,
            org_by_code["ORG_DEMO_TASHKENT_JKH"].id,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            30,
            "Kommunal xo‘jalik + Toshkent shahri qoidasi",
        ),
        (
            "RULE_SAMARKAND_REG",
            "Samarqand viloyati hududiy qoidasi",
            None,
            None,
            sam_prov.id,
            None,
            org_by_code["ORG_DEMO_SAMARKAND_REG"].id,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            40,
            "Samarqand viloyati hududiy boshqarmasiga yo‘naltirish",
        ),
        (
            "RULE_INTERNET_CENTRAL",
            "Internet-provayderlar markaziy nazorati",
            cat_by_code["CAT_FIN_SOC"].id,
            sub_by_code["SOC_INTERNET"].id,
            None,
            None,
            org_by_code["ORG_DEMO_TELECOM_INSPECTION"].id,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            50,
            "Internet-provayderlar bo‘yicha markaziy nazorat qoidasi",
        ),
        (
            "RULE_MOBILE_CENTRAL",
            "Mobil aloqa markaziy nazorati",
            cat_by_code["CAT_FIN_SOC"].id,
            sub_by_code["SOC_MOBILE"].id,
            None,
            None,
            org_by_code["ORG_DEMO_TELECOM_INSPECTION"].id,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            55,
            "Mobil aloqa bo‘yicha markaziy nazorat qoidasi",
        ),
        (
            "RULE_BANK_CENTRAL",
            "Bank va kredit xizmatlari nazorati",
            cat_by_code["CAT_FIN_SOC"].id,
            sub_by_code["FIN_BANKING"].id,
            None,
            None,
            org_by_code["ORG_DEMO_FIN_PROTECTION"].id,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            60,
            "Bank xizmatlari bo‘yicha markaziy qoida",
        ),
        (
            "RULE_CREDITS_CENTRAL",
            "Kreditlar va to‘lovlar nazorati",
            cat_by_code["CAT_FIN_SOC"].id,
            sub_by_code["FIN_CREDITS"].id,
            None,
            None,
            org_by_code["ORG_DEMO_FIN_PROTECTION"].id,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            62,
            "Kreditlar va to‘lovlar bo‘yicha markaziy qoida",
        ),
        (
            "RULE_ADS_CENTRAL",
            "Reklama qonunbuzarliklari nazorati",
            cat_by_code["CAT_ADS"].id,
            None,
            None,
            None,
            org_by_code["ORG_DEMO_ADS_CONTROL"].id,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            70,
            "Reklama kategoriyasi bo‘yicha markaziy qoida",
        ),
        (
            "RULE_TRADE_FALLBACK",
            "Savdo bo‘yicha markaziy zaxira qoida",
            cat_by_code["CAT_TRADE"].id,
            None,
            None,
            None,
            org_by_code["ORG_DEMO_CONSUMER_CENTER"].id,
            None,
            90,
            "Savdo kategoriyasi uchun markaziy zaxira tashkiloti",
        ),
    ]

    for code, name, cid, sid, rid, did, porg, forg, prio, notes in rule_specs:
        if not db.scalar(select(RoutingRule).where(RoutingRule.name == name)):
            db.add(
                RoutingRule(
                    id=str(uuid4()),
                    name=name,
                    category_id=cid,
                    subcategory_id=sid,
                    region_id=rid,
                    district_id=did,
                    primary_organization_id=porg,
                    secondary_organization_ids="[]",
                    fallback_organization_id=forg,
                    priority_order=prio,
                    is_active=True,
                    notes=notes,
                )
            )

    db.flush()
    return {
        "categories": cat_by_code,
        "subcategories": sub_by_code,
        "regions": reg_by_code,
        "districts": dist_by_name,
        "mahallas": mah_by_name,
        "organizations": org_by_code,
    }
