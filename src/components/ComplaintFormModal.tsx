import React, { useEffect, useState } from 'react';
import * as Icon from 'lucide-react';
import { api } from '../api';
import { EMPLOYMENT_OPTIONS, GENDER_OPTIONS, PRIORITY_OPTIONS } from './SharedUI';
import type {
  CategoryItem,
  DistrictItem,
  MahallaItem,
  OrganizationItem,
  RegionItem,
  RoutingTestResult,
  SubcategoryItem,
} from '../types';

export function ComplaintFormModal({
  categories,
  regions,
  organizations,
  requirePassport,
  onClose,
  onCreated,
  onError,
}: {
  categories: CategoryItem[];
  regions: RegionItem[];
  organizations: OrganizationItem[];
  requirePassport: boolean;
  onClose: () => void;
  onCreated: () => void;
  onError: (m: string) => void;
}) {
  // Section A — Personal Information
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [phone, setPhone] = useState('');
  const [passportNumber, setPassportNumber] = useState('');
  const [gender, setGender] = useState("Ko'rsatilmagan");
  const [birthYear, setBirthYear] = useState('');
  const [employmentStatus, setEmploymentStatus] = useState("Ko'rsatilmagan");
  const [consentGiven, setConsentGiven] = useState(true);

  // Section B — Address (Dependent dropdowns)
  const [regionId, setRegionId] = useState('');
  const [districtId, setDistrictId] = useState('');
  const [mahallaId, setMahallaId] = useState('');
  const [districts, setDistricts] = useState<DistrictItem[]>([]);
  const [mahallas, setMahallas] = useState<MahallaItem[]>([]);
  const [street, setStreet] = useState('');
  const [house, setHouse] = useState('');
  const [apartment, setApartment] = useState('');
  const [address, setAddress] = useState('');

  // Section C — Complaint Details
  const [complaintType, setComplaintType] = useState('Shikoyat');
  const [categoryId, setCategoryId] = useState('');
  const [subcategoryId, setSubcategoryId] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [incidentDate, setIncidentDate] = useState('');
  const [incidentLocation, setIncidentLocation] = useState('');
  const [targetEntityName, setTargetEntityName] = useState('');
  const [paymentAmount, setPaymentAmount] = useState('');
  const [requestedResolution, setRequestedResolution] = useState('');

  // Section D & E — AI & Routing
  const [priority, setPriority] = useState('O‘rta');
  const [autoClassify, setAutoClassify] = useState(true);
  const [autoRoute, setAutoRoute] = useState(true);
  const [primaryOrgId, setPrimaryOrgId] = useState('');
  const [routingPreview, setRoutingPreview] = useState<RoutingTestResult | null>(null);

  // Section F — Attachments
  const [files, setFiles] = useState<File[]>([]);
  const [saving, setSaving] = useState(false);

  const selectedCat = categories.find((c) => c.id === categoryId);
  const subcategories: SubcategoryItem[] = selectedCat ? selectedCat.subcategories : [];

  useEffect(() => {
    setDistrictId('');
    setMahallaId('');
    setMahallas([]);
    if (!regionId) {
      setDistricts([]);
      return;
    }
    api.listDistricts(regionId).then(setDistricts).catch(() => setDistricts([]));
  }, [regionId]);

  useEffect(() => {
    setMahallaId('');
    if (!districtId) {
      setMahallas([]);
      return;
    }
    api.listMahallas(districtId).then(setMahallas).catch(() => setMahallas([]));
  }, [districtId]);

  useEffect(() => {
    if (!categoryId && !subcategoryId && !regionId) {
      setRoutingPreview(null);
      return;
    }
    api
      .testRouting({
        category_id: categoryId || null,
        subcategory_id: subcategoryId || null,
        region_id: regionId || null,
        district_id: districtId || null,
      })
      .then(setRoutingPreview)
      .catch(() => setRoutingPreview(null));
  }, [categoryId, subcategoryId, regionId, districtId]);

  const submit = async (e: React.FormEvent, asDraft = false) => {
    e.preventDefault();
    if (!asDraft && requirePassport && !passportNumber.trim()) {
      onError('Tizim siyosatiga ko‘ra pasport/ID raqami majburiy');
      return;
    }
    setSaving(true);
    try {
      const created = await api.createComplaint({
        first_name: firstName,
        last_name: lastName,
        citizen_name: `${firstName} ${lastName}`.trim(),
        phone,
        passport_number: passportNumber,
        gender,
        birth_year: birthYear ? Number(birthYear) : null,
        employment_status: employmentStatus,
        consent_given: consentGiven,
        region_id: regionId || null,
        district_id: districtId || null,
        mahalla_id: mahallaId || null,
        street,
        house,
        apartment,
        address: address || [street, house, apartment].filter(Boolean).join(', '),
        complaint_type: complaintType,
        category_id: categoryId || null,
        subcategory_id: subcategoryId || null,
        title,
        description,
        incident_date: incidentDate,
        incident_location: incidentLocation,
        target_entity_name: targetEntityName,
        payment_amount: paymentAmount,
        requested_resolution: requestedResolution,
        priority,
        auto_classify: autoClassify,
        auto_route: autoRoute && !primaryOrgId,
        primary_organization_id: primaryOrgId || null,
        generate_pdf: !asDraft,
        is_draft: asDraft,
        source: 'MANUAL_FORM',
      });
      for (const f of files) {
        await api.uploadAttachment(created.id, f);
      }
      onCreated();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Murojaatni saqlashda xatolik');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="overlay center-modal" onMouseDown={onClose}>
      <form className="form xwide-modal" onSubmit={(e) => submit(e, false)} onMouseDown={(e) => e.stopPropagation()}>
        <div className="detail-head">
          <div>
            <span>TO‘LIQ RO‘YXATGA OLISH SHAKLI (A–F)</span>
            <h2>Yangi murojaatni ro‘yxatga olish</h2>
          </div>
          <button type="button" className="icon" onClick={onClose}>
            <Icon.X />
          </button>
        </div>

        <div className="form-section">
          <h4>A BO‘LIM — SHAXSIY MA’LUMOTLAR</h4>
          <div className="form-grid-3">
            <label>
              Ism *
              <input required value={firstName} onChange={(e) => setFirstName(e.target.value)} placeholder="Masalan: Farrux" />
            </label>
            <label>
              Familiya *
              <input required value={lastName} onChange={(e) => setLastName(e.target.value)} placeholder="Masalan: Karimov" />
            </label>
            <label>
              Telefon raqami *
              <input required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+998901234567" />
            </label>
            <label>
              Pasport / ID {requirePassport ? '*' : '(ixtiyoriy)'}
              <input
                required={requirePassport}
                value={passportNumber}
                onChange={(e) => setPassportNumber(e.target.value)}
                placeholder="AA1234567"
              />
            </label>
            <label>
              Jinsi
              <select value={gender} onChange={(e) => setGender(e.target.value)}>
                {GENDER_OPTIONS.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Tug‘ilgan yili
              <input
                type="number"
                min={1925}
                max={2015}
                value={birthYear}
                onChange={(e) => setBirthYear(e.target.value)}
                placeholder="1991"
              />
            </label>
          </div>
          <div className="form-grid-2">
            <label>
              Bandlik holati
              <select value={employmentStatus} onChange={(e) => setEmploymentStatus(e.target.value)}>
                {EMPLOYMENT_OPTIONS.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            </label>
            <label className="checkbox-inline">
              <input type="checkbox" checked={consentGiven} onChange={(e) => setConsentGiven(e.target.checked)} />
              <span>Shaxsiy ma’lumotlarni qayta ishlash va shifrlangan saqlashga rozilik bildirildi</span>
            </label>
          </div>
        </div>

        <div className="form-section">
          <h4>B BO‘LIM — MANZIL (BOSQICHMA-BOSQICH HUDUD TANLASH)</h4>
          <div className="form-grid-3">
            <label>
              Viloyat / Shahar
              <select value={regionId} onChange={(e) => setRegionId(e.target.value)}>
                <option value="">Tanlang...</option>
                {regions.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Tuman / Shahar
              <select value={districtId} disabled={!regionId} onChange={(e) => setDistrictId(e.target.value)}>
                <option value="">Tanlang...</option>
                {districts.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Mahalla
              <select value={mahallaId} disabled={!districtId} onChange={(e) => setMahallaId(e.target.value)}>
                <option value="">Tanlang...</option>
                {mahallas.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Ko‘cha
              <input value={street} onChange={(e) => setStreet(e.target.value)} placeholder="Ko‘cha nomi" />
            </label>
            <label>
              Uy
              <input value={house} onChange={(e) => setHouse(e.target.value)} placeholder="12-uy" />
            </label>
            <label>
              Xonadon
              <input value={apartment} onChange={(e) => setApartment(e.target.value)} placeholder="45" />
            </label>
          </div>
          <label>
            To‘liq manzil
            <input
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              placeholder="To‘liq yashash manzili (avtomatik birlashtirilishi mumkin)"
            />
          </label>
        </div>

        <div className="form-section">
          <h4>C BO‘LIM — MUROJAAT TAFSILOTLARI</h4>
          <div className="form-grid-3">
            <label>
              Murojaat turi
              <select value={complaintType} onChange={(e) => setComplaintType(e.target.value)}>
                <option value="Shikoyat">Shikoyat</option>
                <option value="Ariza">Ariza</option>
                <option value="Taklif">Taklif</option>
              </select>
            </label>
            <label>
              Asosiy kategoriya
              <select
                value={categoryId}
                onChange={(e) => {
                  setCategoryId(e.target.value);
                  setSubcategoryId('');
                }}
              >
                <option value="">AI avtomatik aniqlasin</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name_uz} ({c.name_ru})
                  </option>
                ))}
              </select>
            </label>
            <label>
              Subkategoriya
              <select value={subcategoryId} disabled={!categoryId} onChange={(e) => setSubcategoryId(e.target.value)}>
                <option value="">Tanlang...</option>
                {subcategories.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name_uz} ({s.name_ru})
                  </option>
                ))}
              </select>
            </label>
          </div>

          <label>
            Murojaat sarlavhasi *
            <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Qisqa sarlavha" />
          </label>
          <label>
            Murojaatning to‘liq matni *
            <textarea
              required
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Fuqaroning shikoyat yoki muammosini to‘liq kiriting..."
            />
          </label>
          <div className="form-grid-3">
            <label>
              Hodisa sanasi
              <input type="date" value={incidentDate} onChange={(e) => setIncidentDate(e.target.value)} />
            </label>
            <label>
              Tashkilot / korxona nomi
              <input value={targetEntityName} onChange={(e) => setTargetEntityName(e.target.value)} placeholder="Masalan: Supermarket" />
            </label>
            <label>
              To‘lov miqdori
              <input value={paymentAmount} onChange={(e) => setPaymentAmount(e.target.value)} placeholder="Masalan: 150 000 so‘m" />
            </label>
          </div>
          <label>
            Murojaatchining talabi
            <input
              value={requestedResolution}
              onChange={(e) => setRequestedResolution(e.target.value)}
              placeholder="Masalan: Pulni qaytarish yoki xizmatni tiklash"
            />
          </label>
        </div>

        <div className="form-section">
          <h4>D & E BO‘LIM — AI TASNIFLASH VA TASHKILOTGA YO‘NALTIRISH</h4>
          <div className="form-grid-3">
            <label>
              Ustuvorlik
              <select value={priority} onChange={(e) => setPriority(e.target.value)}>
                {PRIORITY_OPTIONS.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Mas’ul tashkilot (qo‘lda tanlash yoki avtomatik)
              <select value={primaryOrgId} onChange={(e) => setPrimaryOrgId(e.target.value)}>
                <option value="">Yo‘naltirish dvigateli avtomatik tanlasin</option>
                {organizations
                  .filter((o) => o.is_active)
                  .map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.official_name}
                    </option>
                  ))}
              </select>
            </label>
            <div className="checkbox-col">
              <label className="checkbox-inline">
                <input type="checkbox" checked={autoClassify} onChange={(e) => setAutoClassify(e.target.checked)} />
                <span>AI ikki bosqichli tasniflash</span>
              </label>
              <label className="checkbox-inline">
                <input type="checkbox" checked={autoRoute} onChange={(e) => setAutoRoute(e.target.checked)} />
                <span>Avtomatik hududiy yo‘naltirish</span>
              </label>
            </div>
          </div>
          {routingPreview && (
            <div className="note">
              <b>Yo‘naltirish prognozi:</b> {routingPreview.explanation}
            </div>
          )}
        </div>

        <div className="form-section">
          <h4>F BO‘LIM — ILOVA HUJJATLAR (PDF, DOCX, JPG, PNG)</h4>
          <input
            type="file"
            multiple
            accept=".pdf,.docx,.doc,.jpg,.jpeg,.png,.txt"
            onChange={(e) => setFiles(Array.from(e.target.files || []))}
          />
          {files.length > 0 && <small>{files.length} ta fayl biriktirildi: {files.map((f) => f.name).join(', ')}</small>}
        </div>

        <div className="form-actions">
          <button type="button" className="secondary" onClick={onClose}>
            Bekor qilish
          </button>
          <button type="button" className="secondary" disabled={saving} onClick={(e) => submit(e, true)}>
            Qoralama sifatida saqlash
          </button>
          <button type="submit" className="primary" disabled={saving}>
            {saving ? 'Saqlanmoqda...' : 'Ro‘yxatga olish va PDF yaratish'}
          </button>
        </div>
      </form>
    </div>
  );
}
