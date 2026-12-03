import React, { useState } from 'react';
import * as Icon from 'lucide-react';
import { api } from '../api';
import { badge } from './SharedUI';

const SAMPLE_SCENARIOS = [
  {
    label: 'Elektr ta’minoti (Zangiota)',
    phone: '+998905551101',
    transcript:
      "AI: Assalomu alaykum! Siz UzBridge AI iste'molchilar huquqlarini himoya qilish murojaatlar markaziga qo'ng'iroq qildingiz.\n" +
      "Fuqaro: Assalomu alaykum. Mening ismim Farrux Karimov, yashash manzilim Toshkent viloyati, Zangiota tumani. Mahallamizda elektr ta'minoti 4 kundan beri uzilib qolmoqda, transformator ishlamayapti.",
  },
  {
    label: 'Muddati o‘tgan mahsulot (Chilonzor)',
    phone: '+998905552202',
    transcript:
      "AI: Assalomu alaykum! Siz UzBridge AI markaziga qo'ng'iroq qildingiz.\n" +
      "Fuqaro: Ismim Dilnoza Rashidova, manzilim Toshkent shahri, Chilonzor tumani. Do'konda muddati o'tgan sut mahsuloti sotilgan, 120 000 so'm to'laganman, qaytarib olishmadi.",
  },
  {
    label: 'Noaniq murojaat (Qo‘lda tekshirish)',
    phone: '+998905553303',
    transcript:
      "Fuqaro: Assalomu alaykum. Ismim Jasur. Kecha bir masala bo'yicha murojaat qilmoqchi edim, lekin hozir batafsil tushuntira olmayman.",
  },
];

export function AICallIntakeModal({
  onClose,
  onDone,
  onError,
}: {
  onClose: () => void;
  onDone: (res: Record<string, unknown>) => void;
  onError: (m: string) => void;
}) {
  const [phone, setPhone] = useState(SAMPLE_SCENARIOS[0].phone);
  const [transcript, setTranscript] = useState(SAMPLE_SCENARIOS[0].transcript);
  const [endedEarly, setEndedEarly] = useState(false);
  const [transferToOp, setTransferToOp] = useState(false);
  const [transferReason, setTransferReason] = useState('Fuqaro operator bilan bog‘lanishni so‘radi');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);

  const run = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api.aiCallIntake({
        caller_phone: phone,
        transcript,
        call_ended_early: endedEarly,
        confirmed_by_citizen: !endedEarly,
        transfer_to_operator: transferToOp,
        transfer_reason: transferToOp ? transferReason : '',
      });
      setResult(res);
      onDone(res);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'AI qabulida xatolik');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="overlay center-modal" onMouseDown={onClose}>
      <div className="form wide-modal" onMouseDown={(e) => e.stopPropagation()}>
        <div className="detail-head">
          <div>
            <span>AI OVOZLI QABUL VA TASNIFLASH SIMULYATORI</span>
            <h2>AI qo‘ng‘iroq qabuli (Stage 1–4)</h2>
          </div>
          <button type="button" className="icon" onClick={onClose}>
            <Icon.X />
          </button>
        </div>

        <div className="row-gap" style={{ marginTop: 10 }}>
          {SAMPLE_SCENARIOS.map((sc) => (
            <button
              key={sc.label}
              type="button"
              className="secondary"
              onClick={() => {
                setPhone(sc.phone);
                setTranscript(sc.transcript);
                setResult(null);
              }}
            >
              {sc.label}
            </button>
          ))}
        </div>

        <form onSubmit={run}>
          <label>
            Qo‘ng‘iroq qiluvchi telefoni
            <input required value={phone} onChange={(e) => setPhone(e.target.value)} />
          </label>
          <label>
            Suhbat transkripsiyasi (O‘zbek / Rus tillarida)
            <textarea
              required
              style={{ minHeight: 120 }}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
            />
          </label>
          <div className="form-grid-2">
            <label className="checkbox-inline">
              <input type="checkbox" checked={endedEarly} onChange={(e) => setEndedEarly(e.target.checked)} />
              <span>Qo‘ng‘iroq erta uzildi (Qoralama sifatida saqlash)</span>
            </label>
            <label className="checkbox-inline">
              <input type="checkbox" checked={transferToOp} onChange={(e) => setTransferToOp(e.target.checked)} />
              <span>Yagona operatorga uzatish</span>
            </label>
          </div>
          {transferToOp && (
            <label>
              Operatorga uzatish sababi
              <input value={transferReason} onChange={(e) => setTransferReason(e.target.value)} />
            </label>
          )}
          <div className="form-actions">
            <button type="button" className="secondary" onClick={onClose}>
              Yopish
            </button>
            <button type="submit" className="primary" disabled={busy}>
              <Icon.Sparkles size={15} /> {busy ? 'Qayta ishlanmoqda...' : 'AI qabul va tasniflashni ishga tushirish'}
            </button>
          </div>
        </form>

        {result && (
          <div className="status-summary-box" style={{ marginTop: 14 }}>
            <div className="row-between">
              <b>{String(result.complaint_number)}</b>
              <div className="row-gap">
                {badge(String(result.status))}
                {badge(String(result.classification_status))}
                {badge(String(result.routing_status))}
              </div>
            </div>
            <p className="muted">
              PDF: {String(result.pdf_status)} · Qoralama: {result.is_draft ? 'Ha' : 'Yo‘q'}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
