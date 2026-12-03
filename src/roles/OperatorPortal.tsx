import { displayValue, IdentityFields } from '../components/SharedUI';
import routes from '../routes.json';
import React, { useEffect, useMemo, useState } from 'react';
import * as Icon from 'lucide-react';
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api';
import {
  PdfButton,
  ProfileView,
  badge,
  formatDateTime,
  formatDuration,
} from '../components/SharedUI';
import type {
  AuthUser,
  CallItem,
  ComplaintDetail,
  ComplaintItem,
  OperatorAvailability,
  OperatorDashboardData,
} from '../types';

export const OPERATOR_NAV: { id: string; path: string; label: string; icon: React.ElementType }[] = [
  { id: 'dashboard', path: routes.operator['dashboard'], label: 'Operator bosh sahifasi', icon: Icon.Headphones },
  { id: 'incoming', path: routes.operator['incoming'], label: "Kiruvchi qo'ng'iroqlar", icon: Icon.PhoneIncoming },
  { id: 'active-call', path: routes.operator['active-call'], label: "Faol qo'ng'iroq", icon: Icon.PhoneCall },
  { id: 'history', path: routes.operator['history'], label: "Qo'ng'iroqlar tarixi", icon: Icon.History },
  { id: 'complaints', path: routes.operator['complaints'], label: 'Murojaatlar', icon: Icon.ClipboardList },
  { id: 'stats', path: routes.operator['stats'], label: 'Shaxsiy statistika', icon: Icon.BarChart3 },
  { id: 'profile', path: routes.operator['profile'], label: 'Profil', icon: Icon.UserCircle },
];

const STATUS_OPTIONS: { value: OperatorAvailability; label: string }[] = [
  { value: 'ONLINE', label: 'ONLINE (Tayyor)' },
  { value: 'BUSY', label: 'BUSY (Band)' },
  { value: 'BREAK', label: 'BREAK (Tanaffus)' },
  { value: 'OFFLINE', label: 'OFFLINE (Oflayn)' },
];

export function OperatorPortal({
  user,
  onUserUpdated,
  currentPath,
  navigate,
  query,
  toast,
  refreshSignal,
  incomingPopupCall,
  onClearIncomingPopup,
}: {
  user: AuthUser;
  onUserUpdated: (u: AuthUser) => void;
  currentPath: string;
  navigate: (path: string) => void;
  query: string;
  toast: (msg: string) => void;
  refreshSignal: number;
  incomingPopupCall: CallItem | null;
  onClearIncomingPopup: () => void;
}) {
  const [dash, setDash] = useState<OperatorDashboardData | null>(null);
  const [incoming, setIncoming] = useState<CallItem[]>([]);
  const [history, setHistory] = useState<CallItem[]>([]);
  const [complaints, setComplaints] = useState<ComplaintItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [dismissedCallId, setDismissedCallId] = useState<string | null>(null);
  const [selectedComplaintId, setSelectedComplaintId] = useState<string | null>(null);
  const [activeNoteText, setActiveNoteText] = useState('');
  const [busyAction, setBusyAction] = useState(false);

  const loadAll = async () => {
    try {
      const [d, inc, hist, cmps] = await Promise.all([
        api.operatorDashboard(),
        api.operatorIncomingCalls(),
        api.operatorCallHistory(),
        api.listComplaints({ page: 1, page_size: 50 }),
      ]);
      setDash(d);
      setIncoming(inc);
      setHistory(hist);
      setComplaints(cmps.items);
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Operator ma’lumotlarini yuklashda xatolik');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [refreshSignal]);

  const activeTab = useMemo(() => {
    const found = OPERATOR_NAV.find((n) => currentPath.startsWith(n.path));
    return found?.id || 'dashboard';
  }, [currentPath]);

  const activeCall = dash?.active_call || null;
  const ringingCall = useMemo(() => {
    if (activeCall) return null;
    if (incomingPopupCall && incomingPopupCall.call_id !== dismissedCallId) {
      return incomingPopupCall;
    }
    const firstRinging = incoming.find(
      (c) => c.status === 'TRANSFERRING_TO_OPERATOR' && c.call_id !== dismissedCallId
    );
    return firstRinging || null;
  }, [activeCall, incomingPopupCall, incoming, dismissedCallId]);

  const handleStatusChange = async (next: OperatorAvailability) => {
    try {
      await api.operatorSetStatus(next);
      toast(`Operator holati: ${next}`);
      await loadAll();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Holatni o‘zgartirib bo‘lmadi');
    }
  };

  const handleAccept = async (callId: string) => {
    setBusyAction(true);
    try {
      const res = await api.operatorAcceptCall(callId);
      onClearIncomingPopup();
      setDismissedCallId(null);
      toast(
        res.telephony_mode === 'asterisk'
          ? 'Qo‘ng‘iroq Asterisk orqali ulandi'
          : 'Qo‘ng‘iroq qabul qilindi (Demo telefoniya rejimi)'
      );
      await loadAll();
      navigate('/operator/active-call');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Qo‘ng‘iroqni qabul qilishda xatolik');
    } finally {
      setBusyAction(false);
    }
  };

  const handleReject = async (callId: string) => {
    setBusyAction(true);
    try {
      await api.operatorRejectCall(callId);
      onClearIncomingPopup();
      setDismissedCallId(callId);
      toast('Qo‘ng‘iroq rad etildi va qayta bog‘lanish ro‘yxatiga o‘tkazildi');
      await loadAll();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Rad etishda xatolik');
    } finally {
      setBusyAction(false);
    }
  };

  const handleSimulateHandoff = async () => {
    setBusyAction(true);
    try {
      const res = await api.simulateIncomingHandoff();
      setDismissedCallId(null);
      toast(
        res.queued
          ? `Operator band: qo‘ng‘iroq navbatga qo‘shildi (#${res.waiting_count})`
          : `AI qo‘ng‘iroq operatorga uzatildi (${res.complaint_number})`
      );
      await loadAll();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Simulyatsiya xatosi');
    } finally {
      setBusyAction(false);
    }
  };

  if (loading || !dash) {
    return <div className="loading-box">Operator ish stoli yuklanmoqda...</div>;
  }

  return (
    <>
      <div className="operator-topbar">
        <div className="row-gap">
          <span className="seat-pill">
            <Icon.Headphones size={15} /> Yagona operator o‘rni (MAX_OPERATOR_SEATS={dash.operator.max_operator_seats})
          </span>
          <span className="seat-pill">
            SIP: <b>{dash.operator.extension}</b>
          </span>
          {badge(dash.operator.status)}
          {dash.waiting_calls_count > 0 && (
            <button className="queue-alert-btn" onClick={() => navigate('/operator/incoming')}>
              <Icon.BellRing size={15} /> Navbatda {dash.waiting_calls_count} ta qo‘ng‘iroq kutmoqda
            </button>
          )}
        </div>

        <div className="row-gap">
          <select
            className="inline-select"
            value={dash.operator.status}
            disabled={Boolean(activeCall)}
            onChange={(e) => handleStatusChange(e.target.value as OperatorAvailability)}
          >
            {activeCall && <option value="ON_CALL">ON_CALL (Qo‘ng‘iroqda)</option>}
            {STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          <button className="secondary" disabled={busyAction} onClick={handleSimulateHandoff}>
            <Icon.PhoneIncoming size={15} /> AI qo‘ng‘iroq sinovi
          </button>
        </div>
      </div>

      {activeTab === 'dashboard' && (
        <OperatorDashboardView
          dash={dash}
          incoming={incoming}
          onAccept={handleAccept}
          onReject={handleReject}
          onOpenActive={() => navigate('/operator/active-call')}
          onOpenComplaint={(id) => setSelectedComplaintId(id)}
          toast={toast}
        />
      )}

      {activeTab === 'incoming' && (
        <IncomingCallsView
          incoming={incoming}
          activeCall={activeCall}
          busy={busyAction}
          onAccept={handleAccept}
          onReject={handleReject}
          onSimulate={handleSimulateHandoff}
          toast={toast}
        />
      )}

      {activeTab === 'active-call' && (
        <ActiveCallView
          call={activeCall}
          waitingCount={dash.waiting_calls_count}
          noteText={activeNoteText}
          setNoteText={setActiveNoteText}
          onRefresh={loadAll}
          onOpenComplaint={(id) => setSelectedComplaintId(id)}
          toast={toast}
        />
      )}

      {activeTab === 'history' && (
        <OperatorHistoryView
          rows={history.filter((c) =>
            `${c.caller_name} ${c.caller_phone} ${c.complaint_number || ''}`.toLowerCase().includes(query.toLowerCase())
          )}
          onOpenComplaint={(id) => setSelectedComplaintId(id)}
        />
      )}

      {activeTab === 'complaints' && (
        <OperatorComplaintsView
          rows={complaints.filter((c) =>
            `${c.complaint_number} ${c.title} ${c.citizen_name}`.toLowerCase().includes(query.toLowerCase())
          )}
          onSelect={(id) => setSelectedComplaintId(id)}
          toast={toast}
        />
      )}

      {activeTab === 'stats' && <OperatorStatsView dash={dash} history={history} />}

      {activeTab === 'profile' && <ProfileView user={user} onUpdated={onUserUpdated} toast={toast} />}

      {ringingCall && (
        <IncomingCallModal
          call={ringingCall}
          busy={busyAction}
          onAccept={() => handleAccept(ringingCall.call_id)}
          onReject={() => handleReject(ringingCall.call_id)}
          onMinimize={() => setDismissedCallId(ringingCall.call_id)}
          toast={toast}
        />
      )}

      {selectedComplaintId && (
        <OperatorComplaintDrawer
          complaintId={selectedComplaintId}
          onClose={() => setSelectedComplaintId(null)}
          onNoteSaved={() => {
            toast('Operator izohi saqlandi');
            loadAll();
          }}
          onError={toast}
        />
      )}
    </>
  );
}

function OperatorDashboardView({
  dash,
  incoming,
  onAccept,
  onReject,
  onOpenActive,
  onOpenComplaint,
  toast,
}: {
  dash: OperatorDashboardData;
  incoming: CallItem[];
  onAccept: (id: string) => void;
  onReject: (id: string) => void;
  onOpenActive: () => void;
  onOpenComplaint: (id: string) => void;
  toast: (m: string) => void;
}) {
  const kpis: [string, string | number, React.ElementType][] = [
    ['Operator holati', dash.operator.status, Icon.Radio],
    ['Faol qo‘ng‘iroq', dash.active_call ? dash.active_call.caller_name : 'Yo‘q', Icon.PhoneCall],
    ['Navbatdagi qo‘ng‘iroqlar', dash.waiting_calls_count, Icon.Users],
    ['Bugungi yakunlangan', dash.today_completed_calls, Icon.CheckCircle2],
    ['AI uzatgan qo‘ng‘iroqlar', dash.transferred_ai_calls, Icon.Sparkles],
    ['O‘rtacha ishlov vaqti', formatDuration(dash.avg_handling_seconds), Icon.Timer],
  ];

  return (
    <section>
      <div className="kpis">
        {kpis.map(([label, val, I]) => (
          <article className="kpi" key={label}>
            <div className="kpi-top">
              <span>{label}</span>
              <div className="soft">
                <I size={18} />
              </div>
            </div>
            <strong>{val}</strong>
          </article>
        ))}
      </div>

      <div className="dashboard-grid">
        <article className="panel">
          <div className="panel-head">
            <div>
              <h3>Faol qo‘ng‘iroq va kiruvchi navbat</h3>
              <p>Yagona operator liniyasi holati</p>
            </div>
          </div>
          {dash.active_call ? (
            <div className="active-summary-card">
              <div className="row-between">
                <b>{dash.active_call.caller_name}</b>
                {badge(dash.active_call.status)}
              </div>
              <p>
                {dash.active_call.caller_phone} · {dash.active_call.complaint_number}
              </p>
              <p className="note">{dash.active_call.ai_summary}</p>
              <button className="primary" onClick={onOpenActive}>
                Faol qo‘ng‘iroq oynasiga o‘tish →
              </button>
            </div>
          ) : incoming.length > 0 ? (
            <div className="incoming-list">
              {incoming.map((c) => (
                <div key={c.call_id} className="incoming-row">
                  <div>
                    <b>
                      {c.caller_name} ({c.caller_phone})
                    </b>
                    <small>
                      {c.complaint_number} · {c.transfer_reason}
                    </small>
                  </div>
                  <div className="row-gap">
                    <button className="primary" onClick={() => onAccept(c.call_id)}>
                      Qo‘ng‘iroqni qabul qilish
                    </button>
                    <button className="secondary" onClick={() => onReject(c.call_id)}>
                      Rad etish
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state">Hozircha kiruvchi qo‘ng‘iroqlar yo‘q.</div>
          )}
        </article>

        <article className="panel">
          <div className="panel-head">
            <div>
              <h3>Biriktirilgan so‘nggi murojaatlar</h3>
              <p>Operatorga tegishli murojaatlar va PDF hujjatlar</p>
            </div>
          </div>
          <div className="activity">
            {dash.recent_complaints.slice(0, 5).map((c) => (
              <div key={c.id} className="clickable-row" onClick={() => onOpenComplaint(c.id)}>
                <span>{c.complaint_number}</span>
                <b>{c.citizen_name}</b>
                <small>{c.category.split(' ')[0]}</small>
                <div className="row-gap" onClick={(e) => e.stopPropagation()}>
                  {badge(c.status)}
                  <PdfButton complaintId={c.id} label="PDF" onError={toast} />
                </div>
              </div>
            ))}
          </div>
        </article>
      </div>
    </section>
  );
}

function IncomingCallsView({
  incoming,
  activeCall,
  busy,
  onAccept,
  onReject,
  onSimulate,
  toast,
}: {
  incoming: CallItem[];
  activeCall: CallItem | null;
  busy: boolean;
  onAccept: (id: string) => void;
  onReject: (id: string) => void;
  onSimulate: () => void;
  toast: (m: string) => void;
}) {
  return (
    <section className="table-wrap">
      <div className="page-head">
        <div>
          <h2>Kiruvchi qo‘ng‘iroqlar va navbat</h2>
          <p>
            {incoming.length} ta kutayotgan qo‘ng‘iroq · AI suhbatni to‘liq uzatadi, fuqarodan qayta so‘ralmaydi
          </p>
        </div>
        <button className="primary" disabled={busy} onClick={onSimulate}>
          <Icon.PhoneIncoming size={16} /> Yangi AI uzatma qo‘ng‘irog‘ini sinash
        </button>
      </div>

      {incoming.length === 0 ? (
        <div className="empty-state">Kutish navbatida qo‘ng‘iroq yo‘q.</div>
      ) : (
        <div className="incoming-cards">
          {incoming.map((c) => (
            <article key={c.call_id} className="panel">
              <div className="row-between">
                <div>
                  <h3>
                    {c.caller_name} · {c.caller_phone}
                  </h3>
                  <small>
                    {c.region} {c.district} · Navbat #{c.queue_position || 1}
                  </small>
                </div>
                <div className="row-gap">
                  {badge(c.priority)}
                  {badge(c.status)}
                </div>
              </div>
              <p>
                <b>Murojaat:</b> {c.complaint_number} — {c.complaint_title}
              </p>
              <p>
                <b>AI uzatish sababi:</b> {c.transfer_reason}
              </p>
              <p className="note">
                <b>AI xulosasi:</b> {c.ai_summary}
              </p>
              {c.transcription && (
                <div className="transcript-box">
                  <b>Joriy transkripsiya:</b>
                  <p className="preline">{c.transcription}</p>
                </div>
              )}
              <div className="row-between">
                {c.complaint_id ? <PdfButton complaintId={c.complaint_id} onError={toast} /> : <span />}
                <div className="row-gap">
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => onReject(c.call_id)}
                  >
                    Rad etish
                  </button>
                  <button
                    className="primary"
                    disabled={busy || Boolean(activeCall)}
                    onClick={() => onAccept(c.call_id)}
                  >
                    Qo‘ng‘iroqni qabul qilish
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

function ActiveCallView({
  call,
  waitingCount,
  noteText,
  setNoteText,
  onRefresh,
  onOpenComplaint,
  toast,
}: {
  call: CallItem | null;
  waitingCount: number;
  noteText: string;
  setNoteText: (v: string) => void;
  onRefresh: () => Promise<void>;
  onOpenComplaint: (id: string) => void;
  toast: (m: string) => void;
}) {
  const [busy, setBusy] = useState(false);

  if (!call) {
    return (
      <section className="panel">
        <div className="empty-state">
          Hozirda faol qo‘ng‘iroq mavjud emas. “Kiruvchi qo‘ng‘iroqlar” bo‘limidan qo‘ng‘iroqni qabul qiling.
        </div>
      </section>
    );
  }

  const runAction = async (fn: () => Promise<unknown>, successMsg: string) => {
    setBusy(true);
    try {
      await fn();
      toast(successMsg);
      await onRefresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Amalni bajarib bo‘lmadi');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="active-call-layout">
      <div className="demo-telephony-banner">
        <Icon.Info size={18} />
        <div>
          <b>
            {call.telephony_mode === 'asterisk'
              ? 'Asterisk ARI jonli telefoniya ulangan'
              : 'DEMO REJIM — Asterisk ARI sozlanmagan'}
          </b>
          <p>
            {call.telephony_mode === 'asterisk'
              ? 'Qo‘ng‘iroq haqiqiy SIP/ARI kanali orqali boshqarilmoqda.'
              : 'Haqiqiy SIP telefoniya ulanmagan; barcha qo‘ng‘iroq boshqaruv amallari backend holatida simulyatsiya qilinmoqda.'}
          </p>
        </div>
        {waitingCount > 0 && <span className="badge yuqori">Navbatda: {waitingCount}</span>}
      </div>

      <div className="dashboard-grid">
        <article className="panel">
          <div className="row-between">
            <div>
              <h2>{call.caller_name}</h2>
              <p>
                {call.caller_phone} · {call.region} {call.district}
              </p>
            </div>
            <div className="row-gap">
              {badge(call.status)}
              {call.is_muted && <span className="badge yuqori">MIKROFON O‘CHIRILGAN</span>}
            </div>
          </div>

          <div className="call-controls-grid">
            <button
              className="secondary"
              disabled={busy}
              onClick={() =>
                runAction(
                  () => api.operatorMuteCall(call.call_id),
                  call.is_muted ? 'Mikrofon yoqildi' : 'Mikrofon o‘chirildi'
                )
              }
            >
              {call.is_muted ? <Icon.Mic size={16} /> : <Icon.MicOff size={16} />}
              {call.is_muted ? 'Mikrofonni yoqish' : "Mikrofonni o'chirish"}
            </button>

            {call.status !== 'ON_HOLD' ? (
              <button
                className="secondary"
                disabled={busy}
                onClick={() => runAction(() => api.operatorHoldCall(call.call_id), "Qo'ng'iroq kutishga qo'yildi")}
              >
                <Icon.Pause size={16} /> Qo‘ng‘iroqni kutishga qo‘yish
              </button>
            ) : (
              <button
                className="primary"
                disabled={busy}
                onClick={() => runAction(() => api.operatorResumeCall(call.call_id), "Qo'ng'iroq davom ettirildi")}
              >
                <Icon.Play size={16} /> Davom ettirish
              </button>
            )}

            {call.complaint_id && (
              <>
                <button className="secondary" onClick={() => onOpenComplaint(call.complaint_id!)}>
                  <Icon.ClipboardList size={16} /> Murojaatni ko‘rish
                </button>
                <PdfButton complaintId={call.complaint_id} label="PDF hujjatini ochish" onError={toast} />
              </>
            )}

            <button
              className="danger-btn"
              disabled={busy}
              onClick={() => runAction(() => api.operatorEndCall(call.call_id), "Qo'ng'iroq yakunlandi")}
            >
              <Icon.PhoneOff size={16} /> Qo‘ng‘iroqni yakunlash
            </button>
          </div>

          <div className="block">
            <h3>Operator izohi qo‘shish</h3>
            <textarea
              placeholder="Qo‘ng‘iroq bo‘yicha operator izohini kiriting..."
              value={noteText}
              onChange={(e) => setNoteText(e.target.value)}
            />
            <button
              className="primary"
              disabled={busy || noteText.trim().length < 2}
              onClick={() =>
                runAction(async () => {
                  await api.operatorAddCallNote(call.call_id, noteText.trim());
                  setNoteText('');
                }, 'Operator izohi saqlandi')
              }
            >
              <Icon.MessageSquarePlus size={15} /> Operator izohi qo‘shish
            </button>
          </div>
        </article>

        <article className="panel">
          <h3>Murojaat konteksti va AI transkripsiyasi</h3>
          <p className="muted">Fuqarodan AI yig‘ib olgan ma’lumotlarni qayta so‘ramang.</p>
          <p>
            <b>Murojaat raqami:</b> {call.complaint_number || '—'} · <b>Kategoriya:</b> {call.complaint_category || '—'}
          </p>
          <p>
            <b>Mavzu:</b> {call.complaint_title || '—'}
          </p>
          <p className="note">
            <b>AI xulosasi:</b> {call.ai_summary}
          </p>
          <div className="transcript-box">
            <b>AI suhbat transkripsiyasi:</b>
            <p className="preline">{call.transcription || 'Mavjud emas'}</p>
          </div>
          {call.notes.length > 0 && (
            <div className="block">
              <h3>Saqlangan izohlar</h3>
              {call.notes.map((n) => (
                <p key={n.id} className="note">
                  <b>{n.author_role}:</b> {n.content}
                </p>
              ))}
            </div>
          )}
        </article>
      </div>
    </section>
  );
}

function OperatorHistoryView({
  rows,
  onOpenComplaint,
}: {
  rows: CallItem[];
  onOpenComplaint: (id: string) => void;
}) {
  return (
    <section className="table-wrap">
      <div className="page-head">
        <div>
          <h2>Qo‘ng‘iroqlar tarixi</h2>
          <p>{rows.length} ta qo‘ng‘iroq</p>
        </div>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Fuqaro</th>
              <th>Telefon</th>
              <th>Vaqt</th>
              <th>Davomiyligi</th>
              <th>Murojaat</th>
              <th>Uzatish sababi</th>
              <th>Holat</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id} onClick={() => c.complaint_id && onOpenComplaint(c.complaint_id)}>
                <td>
                  <b>{c.caller_name}</b>
                </td>
                <td>{c.caller_phone}</td>
                <td>{formatDateTime(c.started_at)}</td>
                <td>{formatDuration(c.duration_seconds)}</td>
                <td>{c.complaint_number || '—'}</td>
                <td className="note-cell">{c.transfer_reason || '—'}</td>
                <td>{badge(c.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function OperatorComplaintsView({
  rows,
  onSelect,
  toast,
}: {
  rows: ComplaintItem[];
  onSelect: (id: string) => void;
  toast: (m: string) => void;
}) {
  return (
    <section className="table-wrap">
      <div className="page-head">
        <div>
          <h2>Operatorga biriktirilgan murojaatlar</h2>
          <p>{rows.length} ta murojaat (faqat ko‘rish, PDF ochish va operator izohi qo‘shish)</p>
        </div>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Murojaat raqami</th>
              <th>Fuqaro</th>
              <th>Mavzu</th>
              <th>Kategoriya</th>
              <th>Muhimlik</th>
              <th>Holat</th>
              <th>PDF</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id} onClick={() => onSelect(c.id)}>
                <td>
                  <b>{c.complaint_number}</b>
                </td>
                <td>
                  {c.citizen_name}
                  <small>{c.citizen_phone}</small>
                </td>
                <td>{c.title}</td>
                <td>{c.category}</td>
                <td>{badge(c.priority)}</td>
                <td>{badge(c.status)}</td>
                <td>
                  <PdfButton complaintId={c.id} onError={toast} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function OperatorStatsView({ dash, history }: { dash: OperatorDashboardData; history: CallItem[] }) {
  const byStatus = ['COMPLETED', 'TRANSFERRING_TO_OPERATOR', 'QUEUED', 'CALLBACK_REQUESTED'].map((s) => ({
    name: s,
    value: history.filter((c) => c.status === s).length,
  }));

  return (
    <section>
      <div className="kpis">
        <article className="kpi">
          <span>Jami ishlov berilgan</span>
          <strong>{dash.total_handled_calls}</strong>
        </article>
        <article className="kpi">
          <span>Bugun yakunlangan</span>
          <strong>{dash.today_completed_calls}</strong>
        </article>
        <article className="kpi">
          <span>O‘rtacha vaqt</span>
          <strong>{formatDuration(dash.avg_handling_seconds)}</strong>
        </article>
      </div>
      <div className="panel" style={{ marginTop: 16 }}>
        <h3>Qo‘ng‘iroqlar natijalari</h3>
        <ResponsiveContainer width="100%" height={240}>
          <BarChart data={byStatus}>
            <XAxis dataKey="name" />
            <YAxis allowDecimals={false} />
            <Tooltip />
            <Bar dataKey="value" fill="#1d62c5" radius={[6, 6, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

function IncomingCallModal({
  call,
  busy,
  onAccept,
  onReject,
  onMinimize,
  toast,
}: {
  call: CallItem;
  busy: boolean;
  onAccept: () => void;
  onReject: () => void;
  onMinimize: () => void;
  toast: (m: string) => void;
}) {
  return (
    <div className="overlay center-modal">
      <div className="form incoming-modal">
        <div className="detail-head">
          <div className="row-gap">
            <div className="pulse">
              <Icon.PhoneIncoming size={22} />
            </div>
            <div>
              <span>KIRUVCHI AI UZATMA QO‘NG‘IROG‘I</span>
              <h2>{call.caller_name}</h2>
            </div>
          </div>
          <button type="button" className="icon" onClick={onMinimize} title="Yashirish">
            <Icon.Minus />
          </button>
        </div>

        <div className="incoming-meta-grid">
          <div>
            <small>Telefon raqami</small>
            <b>{call.caller_phone}</b>
          </div>
          <div>
            <small>Murojaat ID</small>
            <b>{call.complaint_number || call.complaint_id || '—'}</b>
          </div>
          <div>
            <small>Muhimlik</small>
            <div>{badge(call.priority)}</div>
          </div>
        </div>

        <p>
          <b>AI transfer sababi:</b> {call.transfer_reason || 'Operator bilan bog‘lanish so‘raldi'}
        </p>
        <p className="note">
          <b>AI suhbat xulosasi:</b> {call.ai_summary}
        </p>
        {call.transcription && (
          <div className="transcript-box">
            <b>Joriy transkripsiya:</b>
            <p className="preline">{call.transcription}</p>
          </div>
        )}

        <div className="row-between" style={{ marginTop: 14 }}>
          {call.complaint_id ? <PdfButton complaintId={call.complaint_id} onError={toast} /> : <span />}
          <div className="row-gap">
            <button type="button" className="secondary" disabled={busy} onClick={onReject}>
              Rad etish
            </button>
            <button type="button" className="primary" disabled={busy} onClick={onAccept}>
              <Icon.Phone size={16} /> Qo‘ng‘iroqni qabul qilish
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function OperatorComplaintDrawer({
  complaintId,
  onClose,
  onNoteSaved,
  onError,
}: {
  complaintId: string;
  onClose: () => void;
  onNoteSaved: () => void;
  onError: (m: string) => void;
}) {
  const [detail, setDetail] = useState<ComplaintDetail | null>(null);
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);

  const load = async () => {
    try {
      setDetail(await api.getComplaint(complaintId));
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Yuklashda xatolik');
    }
  };

  useEffect(() => {
    load();
  }, [complaintId]);

  return (
    <div className="overlay" onMouseDown={onClose}>
      <aside className="detail" onMouseDown={(e) => e.stopPropagation()}>
        <div className="detail-head">
          <div>
            <span>OPERATOR MUROJAAT KO‘RISHI</span>
            <h2>{detail?.complaint_number || '...'}</h2>
          </div>
          <button className="icon" onClick={onClose}>
            <Icon.X />
          </button>
        </div>
        {!detail ? (
          <div className="loading-box">Yuklanmoqda...</div>
        ) : (
          <>
            <div className="person">
              <div className="avatar big">
                {detail.citizen_name
                  .split(' ')
                  .map((x) => x[0])
                  .join('')
                  .slice(0, 2)}
              </div>
              <div>
                <h3>{detail.citizen_name}</h3>
                <p>{detail.citizen_phone}</p>
              </div>
            </div>
            <section className="block">
              <IdentityFields citizen={detail.citizen} />
              <p>Pasport / ID · <b>{displayValue(detail.citizen?.passport_masked)}</b></p>
              <h3>Murojaat tafsilotlari</h3>
              {detail.incident_location && <p><b>Voqea joyi</b> · {detail.incident_location}</p>}
              <p>
                <b>{detail.title}</b>
              </p>
              <p>{detail.description}</p>
              <div className="tags">
                {badge(detail.status)}
                {badge(detail.priority)}
              </div>
              <div className="pdf-row">
                <PdfButton complaintId={detail.id} label="PDF hujjatini ochish" onError={onError} />
              </div>
            </section>
            {detail.call?.transcription && (
              <section className="block">
                <h3>AI suhbat transkripsiyasi</h3>
                <p className="preline">{detail.call.transcription}</p>
              </section>
            )}
            <section className="block">
              <h3>Operator izohi qo‘shish</h3>
              <textarea
                placeholder="Qo‘ng‘iroq yoki murojaat bo‘yicha operator izohi..."
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <button
                className="primary"
                disabled={saving || note.trim().length < 2}
                onClick={async () => {
                  setSaving(true);
                  try {
                    await api.addOperatorNote(detail.id, note.trim(), detail.call_id);
                    setNote('');
                    await load();
                    onNoteSaved();
                  } catch (err) {
                    onError(err instanceof Error ? err.message : 'Xatolik');
                  } finally {
                    setSaving(false);
                  }
                }}
              >
                Operator izohi qo‘shish
              </button>
              {detail.notes.map((n) => (
                <p key={n.id} className="note">
                  <b>{n.author_name || n.author_role}:</b> {n.content}
                </p>
              ))}
            </section>
          </>
        )}
      </aside>
    </div>
  );
}
