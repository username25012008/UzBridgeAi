from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .ai_engine import run_two_stage_classification
from .auth import hash_password
from .config import settings
from .db import SessionLocal
from .directories import seed_official_directories
from .models import (
    ApprovalHistory,
    ApprovalRequest,
    Call,
    Citizen,
    CitizenPersonalData,
    Complaint,
    ComplaintAIAnalysis,
    ComplaintDocument,
    ComplaintDocumentVersion,
    ComplaintNote,
    ComplaintStatusHistory,
    DirectorProfile,
    Notification,
    Operator,
    OperatorProfile,
    RegionalManagerProfile,
    User,
)
from .pdf_service import generate_complaint_pdf
from .routing_engine import apply_routing_to_complaint, evaluate_routing
from .security import encrypt_passport, mask_passport


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


DEMO_ACCOUNTS = [
    ("manager", "Manager123!", "Aziza Nematova", "REGIONAL_MANAGER"),
    ("operator", "Operator123!", "UzBridge operatori", "OPERATOR"),
    ("director", "Director123!", "Jasur Alimov", "DIRECTOR"),
]


def ensure_single_operator(db: Session, operator_user: User | None = None) -> Operator:
    if settings.max_operator_seats != 1:
        raise RuntimeError("MAX_OPERATOR_SEATS must be 1")
    operators = db.scalars(select(Operator)).all()
    if len(operators) > settings.max_operator_seats:
        primary = operators[0]
        for extra in operators[1:]:
            db.delete(extra)
        db.flush()
    else:
        primary = operators[0] if operators else None

    if not primary:
        primary = Operator(
            id=str(uuid4()),
            user_id=operator_user.id if operator_user else None,
            name=operator_user.full_name if operator_user else "UzBridge operatori",
            extension=settings.operator_extension,
            availability_status="ONLINE",
        )
        db.add(primary)
        db.flush()
    elif operator_user and not primary.user_id:
        primary.user_id = operator_user.id
        primary.name = operator_user.full_name
        db.flush()
    return primary


def seed_users_and_profiles(db: Session) -> dict[str, User]:
    users_by_role: dict[str, User] = {}
    for username, password, full_name, role in DEMO_ACCOUNTS:
        user = db.scalar(select(User).where(User.username == username))
        if not user:
            user = User(
                id=str(uuid4()),
                username=username,
                password_hash=hash_password(password),
                full_name=full_name,
                role=role,
                is_active=True,
            )
            db.add(user)
            db.flush()
        users_by_role[role] = user

        if role == "OPERATOR":
            if not db.get(OperatorProfile, user.id):
                db.add(
                    OperatorProfile(
                        user_id=user.id,
                        extension=settings.operator_extension,
                        availability_status="ONLINE",
                    )
                )
            ensure_single_operator(db, user)
        elif role == "REGIONAL_MANAGER":
            if not db.get(RegionalManagerProfile, user.id):
                db.add(
                    RegionalManagerProfile(
                        user_id=user.id,
                        department="Hududiy murojaatlar boshqarmasi",
                        region="Toshkent shahri",
                    )
                )
        elif role == "DIRECTOR":
            if not db.get(DirectorProfile, user.id):
                db.add(
                    DirectorProfile(
                        user_id=user.id,
                        position="Bosh direktor",
                        department="Markaziy boshqaruv",
                    )
                )
    db.flush()
    return users_by_role


def seed_demo_domain_data(db: Session, users_by_role: dict[str, User], dirs: dict) -> None:
    complaint_count = db.scalar(select(func.count(Complaint.id))) or 0
    if complaint_count >= 3:
        return

    operator = ensure_single_operator(db, users_by_role.get("OPERATOR"))
    manager = users_by_role["REGIONAL_MANAGER"]
    director = users_by_role["DIRECTOR"]
    op_user = users_by_role["OPERATOR"]
    now = utcnow()

    reg_map = dirs["regions"]
    dist_map = dirs["districts"]
    mah_map = dirs["mahallas"]
    cat_map = dirs["categories"]
    sub_map = dirs["subcategories"]

    citizens_seed = [
        ("Farrux", "Karimov", "+998901234501", "REG_TASHKENT_CITY", "Chilonzor tumani", "Chilonzor-1 MFY", "Chilonzor 1-kvartal, 12-uy, 45-xonadon", "Erkak", 1991, "Ishlaydi", "AA1234501"),
        ("Madina", "To‘xtayeva", "+998901234502", "REG_TASHKENT_PROV", "Zangiota tumani", "Eshonguzar MFY", "Mustaqillik ko‘chasi, 44-uy", "Ayol", 1988, "Tadbirkor", "AB2345602"),
        ("Jasur", "Qodirov", "+998901234503", "REG_SAMARKAND", "Samarqand shahri", "Registon MFY", "Amir Temur ko‘chasi, 18-uy", "Erkak", 1995, "Ishlaydi", "AC3456703"),
        ("Dilshod", "Abdullayev", "+998901234504", "REG_FERGANA", "Farg‘ona shahri", "Kirguli MFY", "Navoiy shoh ko‘chasi, 7-uy", "Erkak", 1984, "Tadbirkor", ""),
        ("Mohira", "Rahimova", "+998901234505", "REG_TASHKENT_CITY", "Yunusobod tumani", "Minor MFY", "Minor massivi, 23-uy, 10-xonadon", "Ayol", 1998, "Talaba", "AD4567805"),
        ("Sardor", "Ismoilov", "+998901234506", "REG_BUKHARA", "Buxoro shahri", "Labi Hovuz MFY", "Ibn Sino ko‘chasi, 9-uy", "Erkak", 1979, "Ishlaydi", ""),
        ("Nodira", "Usmonova", "+998901234507", "REG_TASHKENT_CITY", "Mirzo Ulug‘bek tumani", "Qorasuv MFY", "Qorasuv-4, 5-uy, 19-xonadon", "Ayol", 1962, "Pensiyada", "AE5678907"),
        ("Bekzod", "Aliyev", "+998901234508", "REG_ANDIJAN", "Andijon shahri", "Bobur MFY", "Bobur shoh ko‘chasi, 31-uy", "Erkak", 1993, "Vaqtincha ishsiz", ""),
    ]

    citizens: list[Citizen] = []
    personal_by_cid: dict[str, CitizenPersonalData] = {}
    for idx, (fn, ln, phone, reg_code, dist_name, mah_name, addr, gender, birth_yr, emp, passport_plain) in enumerate(citizens_seed):
        reg = reg_map[reg_code]
        dist = dist_map[(reg_code, dist_name)]
        mah = mah_map.get((dist.id, mah_name))
        existing = db.scalar(select(Citizen).where(Citizen.phone == phone))
        if not existing:
            existing = Citizen(
                id=str(uuid4()),
                full_name=f"{fn} {ln}",
                first_name=fn,
                last_name=ln,
                phone=phone,
                region_id=reg.id,
                district_id=dist.id,
                mahalla_id=mah.id if mah else None,
                region=reg.name_uz,
                district=dist.name_uz,
                mahalla=mah.name_uz if mah else "",
                address=addr,
                email=f"{fn.lower()}.{ln.lower()}@demo.uz",
                created_at=now - timedelta(days=idx + 1),
            )
            db.add(existing)
            db.flush()
            pd = CitizenPersonalData(
                citizen_id=existing.id,
                first_name=fn,
                last_name=ln,
                encrypted_passport_number=encrypt_passport(passport_plain),
                passport_masked=mask_passport(passport_plain) if passport_plain else "NOT_PROVIDED",
                gender=gender,
                birth_year=birth_yr,
                employment_status=emp,
                region_id=reg.id,
                district_id=dist.id,
                mahalla_id=mah.id if mah else None,
                address=addr,
                consent_given=True,
                retention_until=now + timedelta(days=365),
            )
            db.add(pd)
            db.flush()
        else:
            pd = db.get(CitizenPersonalData, existing.id)
        citizens.append(existing)
        if pd:
            personal_by_cid[existing.id] = pd

    complaints_spec = [
        ("M-2026-1001", citizens[1], "CAT_JKH", "JKH_ELECTRICITY",
         "Zangiota tumanida elektr ta’minoti tez-tez uzilishi",
         "Zangiota tumani Eshonguzar mahallasida so‘nggi 5 kundan beri elektr energiyasi kuniga 6-7 soatlab o‘chib qolmoqda, kuchlanish pastligi sababli maishiy texnika zarar ko‘rmoqda.",
         "Yuqori", "Yangi", "Salbiy", "Hududiy elektr tarmoqlari", "250 000 so‘m", 0),
        ("M-2026-1002", citizens[0], "CAT_TRADE", "TRADE_EXPIRED",
         "Chilonzor tumanidagi supermarketda muddati o‘tgan mahsulot sotilishi",
         "Chilonzor tumani Qatortol bozoridagi oziq-ovqat do‘konida yaroqlilik muddati 2 oy oldin tugagan sut mahsulotlari sotuvda turibdi va sotuvchi almashtirishdan bosh tortdi.",
         "Shoshilinch", "Ko‘rib chiqilmoqda", "Salbiy", "Chilonzor Savdo Markazi", "85 000 so‘m", 1),
        ("M-2026-1003", citizens[4], "CAT_FIN_SOC", "SOC_INTERNET",
         "Internet tezligi shartnomadan 4 barobar past",
         "Yunusobod tumanida uy interneti tezligi shartnomadagi 100 Mbit/s o‘rniga 18 Mbit/s dan oshmayapti. Provayder texnik yordami muammoni hal qilmayapti.",
         "Yuqori", "Yangi", "Salbiy", "Demo Telecom Provider", "190 000 so‘m", 2),
        ("M-2026-1004", citizens[2], "CAT_FIN_SOC", "FIN_BANKING",
         "Bank kartasidan ruxsatsiz komissiya yechib olingan",
         "Samarqand shahrida bank mobil ilovasi orqali o‘tkazma vaqtida oldindan ogohlantirilmasdan qo‘shimcha komissiya ushlab qolindi.",
         "Shoshilinch", "Yangi", "Salbiy", "Demo Tijorat Bank", "145 000 so‘m", 3),
        ("M-2026-1005", citizens[3], "CAT_TRADE", "TRADE_RETURN",
         "Nuqsonli maishiy texnika 14 kun ichida qaytarib olinmadi",
         "Farg‘ona shahridagi texnika do‘konidan sotib olingan kir yuvish mashinasi 3 kunda ishlamay qoldi, kafolat muddatiga qaramay do‘kon qaytarishni rad etmoqda.",
         "Yuqori", "Hal etildi", "Ijobiy", "Farg‘ona Texnika Savdo", "4 200 000 so‘m", 4),
        ("M-2026-1006", citizens[6], "CAT_ADS", "ADS_MISLEADING",
         "Chalg‘ituvchi chegirma reklamasi bo‘yicha e’tiroz",
         "Toshkent shahrida 70 foiz chegirma haqidagi reklama bannerida ko‘rsatilgan narx kassada qo‘llanilmadi va qo‘shimcha shartlar yashirilgan.",
         "O‘rta", "Yangi", "Salbiy", "Mega Chegirma Reklama", "", 5),
        ("M-2026-1007", citizens[5], "CAT_JKH", "JKH_HEATING",
         "Issiq suv ta’minoti asossiz uzilgan",
         "Buxoro shahri Labi Hovuz mahallasida 4 kundan beri issiq suv yo‘q, ta’mirlash jadvali haqida ma’lumot berilmagan.",
         "O‘rta", "Tashkilotga yuborildi", "Neytral", "Buxoro Issiqlik Tarmog‘i", "", 6),
        ("M-2026-1008", citizens[7], "CAT_FIN_SOC", "FIN_CREDITS",
         "Kredit shartnomasidagi yashirin to‘lovlar",
         "Andijon shahrida iste’mol krediti rasmiylashtirishda majburiy sug‘urta va konsalting to‘lovlari oldindan tushuntirilmagan.",
         "Yuqori", "Qo‘lda tekshirish kerak", "Salbiy", "Demo Kredit Tashkiloti", "600 000 so‘m", 7),
    ]

    created_complaints: list[Complaint] = []
    for num, citizen, cat_code, sub_code, title, desc, prio, status, sentiment, target_org, amount, days_ago in complaints_spec:
        existing_cmp = db.scalar(select(Complaint).where(Complaint.complaint_number == num))
        if existing_cmp:
            created_complaints.append(existing_cmp)
            continue

        cat_obj = cat_map[cat_code]
        sub_obj = sub_map[sub_code]
        started = now - timedelta(days=days_ago, hours=2)
        ended = started + timedelta(minutes=4, seconds=10)
        transcript = (
            f"AI: Assalomu alaykum! Siz UzBridge AI iste'molchilar huquqlarini himoya qilish murojaatlar markaziga qo'ng'iroq qildingiz. Sizga qanday yordam bera olaman?\n"
            f"Fuqaro ({citizen.full_name}): Assalomu alaykum. Mening ismim {citizen.full_name}, manzilim {citizen.region}, {citizen.district}. {desc}\n"
            f"AI: Sizning ismingiz {citizen.first_name}, yashash manzilingiz {citizen.region}, {citizen.district}. Ma'lumotlar to'g'rimi?\n"
            f"Fuqaro: Ha, to'g'ri.\n"
            f"AI: Rahmat, murojaatingiz {num} raqami bilan ro‘yxatga olindi."
        )

        call = Call(
            id=str(uuid4()),
            caller_phone=citizen.phone,
            citizen_id=citizen.id,
            status="COMPLETED",
            language="uz",
            ai_handled=True,
            transferred_to_operator=(days_ago % 3 == 0),
            transfer_reason="Fuqaro operator bilan bog‘lanishni so‘radi" if days_ago % 3 == 0 else "",
            transcription=transcript,
            ai_summary=f"Fuqaro {citizen.full_name} ({citizen.region}, {citizen.district}) — {title}.",
            handled_by_user_id=op_user.id if days_ago % 3 == 0 else None,
            duration_seconds=250 + days_ago * 19,
            started_at=started,
            ended_at=ended,
        )
        db.add(call)
        db.flush()

        ai_res = run_two_stage_classification(
            db,
            complaint_text=desc,
            transcript=transcript,
            address_text=f"{citizen.region}, {citizen.district}",
            caller_phone=citizen.phone,
            explicit_region_id=citizen.region_id,
            explicit_district_id=citizen.district_id,
            explicit_category_id=cat_obj.id,
            explicit_subcategory_id=sub_obj.id,
        )
        routing_res = evaluate_routing(
            db,
            category_id=cat_obj.id,
            subcategory_id=sub_obj.id,
            region_id=citizen.region_id,
            district_id=citizen.district_id,
            secondary_category_codes=ai_res["validated"].get("secondary_category_codes"),
        )

        comp = Complaint(
            id=str(uuid4()),
            complaint_number=num,
            citizen_id=citizen.id,
            call_id=call.id,
            category_id=cat_obj.id,
            subcategory_id=sub_obj.id,
            complaint_type="Shikoyat",
            title=title,
            description=desc,
            original_complaint_text=desc,
            incident_date=(now - timedelta(days=days_ago + 1)).strftime("%Y-%m-%d"),
            incident_location=f"{citizen.region}, {citizen.district}",
            target_entity_name=target_org,
            payment_amount=amount,
            requested_resolution="Qonuniy chora ko‘rish va iste’molchi huquqini tiklash",
            category=cat_obj.name_uz,
            subcategory=sub_obj.name_uz,
            priority=prio,
            status=status,
            sentiment=sentiment,
            region_id=citizen.region_id,
            district_id=citizen.district_id,
            mahalla_id=citizen.mahalla_id,
            original_address_text=citizen.address,
            classification_status="AI_CLASSIFIED",
            dispatch_status="DISPATCHED" if status == "Tashkilotga yuborildi" else "NOT_READY",
            source="AI_CALL",
            is_draft=False,
            assigned_operator_id=operator.id,
            ai_summary=ai_res["validated"]["summary"],
            is_demo=True,
            created_at=started,
            updated_at=started,
        )
        db.add(comp)
        db.flush()
        call.complaint_id = comp.id

        apply_routing_to_complaint(db, comp, routing_res, actor_id=None, method="RULE_ENGINE")
        db.add(
            ComplaintAIAnalysis(
                id=str(uuid4()),
                complaint_id=comp.id,
                provider_name=ai_res["provider_name"],
                model_name=ai_res["model_name"],
                raw_json=json.dumps(ai_res["raw"], ensure_ascii=False),
                validated_json=json.dumps(ai_res["validated"], ensure_ascii=False),
                category_code=cat_obj.code,
                subcategory_code=sub_obj.code,
                confidence=ai_res["validated"]["confidence"],
                sentiment=sentiment,
                priority=prio,
                keywords=json.dumps(ai_res["validated"]["keywords"], ensure_ascii=False),
                recommended_action=ai_res["validated"]["recommended_action"],
                routing_reason=ai_res["validated"]["routing_reason"],
                summary=ai_res["validated"]["summary"],
                needs_manual_classification=False,
            )
        )
        db.add(
            ComplaintStatusHistory(
                id=str(uuid4()),
                complaint_id=comp.id,
                previous_status="",
                new_status=status,
                actor_role="SYSTEM",
                reason="AI qo‘ng‘iroq markazi orqali ro‘yxatga olindi",
                created_at=started,
            )
        )

        # Generate initial PDF document + version record
        doc = ComplaintDocument(
            id=str(uuid4()),
            complaint_id=comp.id,
            version=1,
            file_name=f"{comp.complaint_number}_v1.pdf",
            generation_status="GENERATING",
        )
        db.add(doc)
        db.flush()
        org_obj = None
        if comp.primary_organization_id:
            from .models import Organization
            org_obj = db.get(Organization, comp.primary_organization_id)
        pd = personal_by_cid.get(citizen.id)
        pdf_path = generate_complaint_pdf(
            comp,
            citizen,
            call,
            doc,
            personal_data=pd,
            organization=org_obj,
            passport_display=pd.passport_masked if pd else "NOT_PROVIDED",
            version_stage="ORIGINAL_AI",
        )
        doc.storage_path = str(pdf_path)
        doc.file_size = pdf_path.stat().st_size
        doc.generation_status = "READY"
        db.add(
            ComplaintDocumentVersion(
                id=str(uuid4()),
                complaint_id=comp.id,
                document_id=doc.id,
                version=1,
                version_stage="ORIGINAL_AI",
                file_name=doc.file_name,
                storage_path=doc.storage_path,
                file_size=doc.file_size,
                includes_full_passport=False,
            )
        )
        created_complaints.append(comp)

    db.flush()

    existing_req_count = db.scalar(select(func.count(ApprovalRequest.id))) or 0
    if existing_req_count == 0 and len(created_complaints) >= 5:
        c_pending = created_complaints[1]
        req_pending = ApprovalRequest(
            id=str(uuid4()),
            complaint_id=c_pending.id,
            submitted_by=manager.id,
            current_status=c_pending.status,
            proposed_status="Tashkilotga yuborildi",
            manager_note="Chilonzor savdo nazoratiga rasmiy tekshiruv uchun yuborishga tayyor.",
            approval_status="PENDING_APPROVAL",
            created_at=now - timedelta(hours=3),
            updated_at=now - timedelta(hours=3),
        )
        db.add(req_pending)
        db.flush()
        db.add(
            ApprovalHistory(
                id=str(uuid4()),
                approval_request_id=req_pending.id,
                complaint_id=c_pending.id,
                action="SUBMITTED",
                actor_id=manager.id,
                previous_status=c_pending.status,
                new_status=req_pending.proposed_status,
                comment=req_pending.manager_note,
                created_at=now - timedelta(hours=3),
            )
        )
        db.add(
            Notification(
                id=str(uuid4()),
                recipient_user_id=director.id,
                title="Yangi tasdiqlash so‘rovi",
                description=f"{c_pending.complaint_number} murojaati bo‘yicha hududiy menejer tasdiqlash so‘rovi yubordi.",
                notification_type="complaint.approval.submitted",
                related_complaint_id=c_pending.id,
                related_approval_id=req_pending.id,
                is_read=False,
                created_at=now - timedelta(hours=3),
            )
        )

        c_approved = created_complaints[4]
        req_approved = ApprovalRequest(
            id=str(uuid4()),
            complaint_id=c_approved.id,
            submitted_by=manager.id,
            current_status="Menedjer ko'rib chiqmoqda",
            proposed_status="Hal etildi",
            manager_note="Sotuvchi mablag‘ni to‘liq qaytardi, fuqaro tasdiqladi.",
            approval_status="APPROVED",
            reviewed_by=director.id,
            reviewed_at=now - timedelta(days=1),
            created_at=now - timedelta(days=1, hours=3),
            updated_at=now - timedelta(days=1),
        )
        db.add(req_approved)
        db.flush()
        db.add(
            ApprovalHistory(
                id=str(uuid4()),
                approval_request_id=req_approved.id,
                complaint_id=c_approved.id,
                action="APPROVED",
                actor_id=director.id,
                previous_status="Menedjer ko'rib chiqmoqda",
                new_status="Hal etildi",
                comment=req_approved.manager_note,
                created_at=now - timedelta(days=1),
            )
        )
        db.add(
            ComplaintNote(
                id=str(uuid4()),
                complaint_id=c_approved.id,
                author_id=manager.id,
                author_role="REGIONAL_MANAGER",
                note_type="MANAGER_NOTE",
                content=req_approved.manager_note,
                created_at=now - timedelta(days=1),
            )
        )

    db.commit()


def run_seed(db: Session | None = None) -> None:
    if db is not None:
        dirs = seed_official_directories(db)
        users = seed_users_and_profiles(db)
        seed_demo_domain_data(db, users, dirs)
        return
    with SessionLocal() as session:
        dirs = seed_official_directories(session)
        users = seed_users_and_profiles(session)
        seed_demo_domain_data(session, users, dirs)


if __name__ == "__main__":
    run_seed()
    print("UzBridge AI directories, demo accounts, and intelligent complaint data seeded.")
