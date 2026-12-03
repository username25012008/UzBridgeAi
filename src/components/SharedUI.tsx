import React, { useState } from 'react';
import * as Icon from 'lucide-react';
import { api } from '../api';
import type { AuthUser, ComplaintDetail, NotificationItem, Role } from '../types';

export const COMPLAINT_STATUSES = [
  'Yangi',
  'AI tomonidan qabul qilindi',
  'Tasniflanmoqda',
  "Qo'lda tekshirish kerak",
  'Tashkilot belgilanmagan',
  "Menedjer ko'rib chiqmoqda",
  "Rahbar tasdig'ida",
  'Tasdiqlandi',
  'Rad etildi',
  'Tashkilotga yuborildi',
  'Jarayonda',
  'Javob olindi',
  'Hal etildi',
  'Yopildi',
];

export const GENDER_OPTIONS = ['Erkak', 'Ayol', "Ko'rsatilmagan"];
export const EMPLOYMENT_OPTIONS = [
  'Ishlaydi',
  'Vaqtincha ishsiz',
  'Talaba',
  'Tadbirkor',
  'Pensiyada',
  'Boshqa',
  "Ko'rsatilmagan",
];

export const PRIORITY_OPTIONS = ['Past', 'O‘rta', 'Yuqori', 'Shoshilinch'];

export function displayValue(value?: string | null) {
  return value && !['NOT_PROVIDED', 'UNKNOWN'].includes(value) ? value : '—';
}

export function IdentityFields({ citizen }: { citizen: Pick<NonNullable<ComplaintDetail['citizen']>, 'first_name' | 'last_name' | 'birth_date' | 'birth_year'> | null }) {
  if (!citizen) return null;
  const birth = citizen.birth_date?.split('-').reverse().join('.') || citizen.birth_year?.toString();
  return <div className="kv-grid">
    <div><small>Ism</small><b>{displayValue(citizen.first_name)}</b></div>
    <div><small>Familiya</small><b>{displayValue(citizen.last_name)}</b></div>
    <div><small>{citizen.birth_date ? 'Tug‘ilgan sana' : 'Tug‘ilgan yil'}</small><b>{displayValue(birth)}</b></div>
  </div>;
}

export function formatDateTime(value?: string | null): string {
  if (!value) return '—';
  const d = new Date(value.endsWith('Z') ? value : `${value}Z`);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString('uz-UZ', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatDuration(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export function approvalBadgeLabel(status: string): string {
  switch (status) {
    case 'PENDING_APPROVAL':
      return "Rahbar tasdig'ida";
    case 'APPROVED':
      return 'Tasdiqlandi';
    case 'REJECTED':
      return 'Rad etildi';
    case 'RETURNED':
      return 'Qaytarildi';
    case 'CANCELLED':
      return 'Bekor qilindi';
    case 'READY_FOR_DISPATCH':
      return 'Yuborishga tayyor (READY_FOR_DISPATCH)';
    case 'DISPATCH_PENDING':
      return 'Yuborish kutilmoqda';
    case 'DISPATCHED':
      return 'Tashkilotga yuborildi';
    case 'DISPATCH_FAILED':
      return 'Yuborishda xatolik';
    default:
      return status;
  }
}

export function badge(status: string) {
  const label = approvalBadgeLabel(status);
  const cls = status
    .toLowerCase()
    .replaceAll(' ', '-')
    .replaceAll('‘', '')
    .replaceAll("'", '')
    .replaceAll('_', '-');
  return <span className={`badge ${cls}`}>{label}</span>;
}

export function roleLabel(role: Role): string {
  if (role === 'OPERATOR') return 'Operator';
  if (role === 'REGIONAL_MANAGER') return 'Hududiy menejer';
  return 'Direktor';
}

export function PdfButton({
  complaintId,
  version,
  label = 'PDF ni ochish',
  onError,
}: {
  complaintId: string;
  version?: number;
  label?: string;
  onError?: (msg: string) => void;
}) {
  const [busy, setBusy] = useState(false);

  const open = async (e: React.MouseEvent) => {
    e.stopPropagation();
    setBusy(true);
    try {
      await api.openComplaintPdf(complaintId, version);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'PDF ochishda xatolik';
      if (onError) onError(msg);
      else alert(msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <button type="button" className="pdf-button" disabled={busy} onClick={open}>
      <Icon.FileText size={14} />
      {busy ? 'Yaralmoqda...' : label}
    </button>
  );
}

export function AccessDenied({
  currentRole,
  attemptedPath,
  onGoHome,
}: {
  currentRole: Role;
  attemptedPath: string;
  onGoHome: () => void;
}) {
  return (
    <div className="access-denied-shell">
      <div className="access-denied-card">
        <div className="denied-icon">
          <Icon.ShieldAlert size={36} />
        </div>
        <h2>Kirish rad etildi (403)</h2>
        <p>
          Sizning <b>{roleLabel(currentRole)}</b> rolingiz <code>{attemptedPath}</code> sahifasiga kirish huquqiga ega emas.
        </p>
        <button type="button" className="primary" onClick={onGoHome}>
          <Icon.ArrowLeft size={16} /> O‘z bosh sahifamga qaytish
        </button>
      </div>
    </div>
  );
}

export function NotificationsView({
  items,
  onMarkRead,
  onMarkAllRead,
  onOpenComplaint,
}: {
  items: NotificationItem[];
  onMarkRead: (id: string) => Promise<void>;
  onMarkAllRead: () => Promise<void>;
  onOpenComplaint?: (complaintId: string, approvalId?: string | null) => void;
}) {
  const [filter, setFilter] = useState<'all' | 'unread'>('all');
  const shown = filter === 'unread' ? items.filter((n) => !n.is_read) : items;

  return (
    <section className="table-wrap">
      <div className="page-head">
        <div>
          <h2>Bildirishnomalar</h2>
          <p>{items.filter((n) => !n.is_read).length} ta o‘qilmagan xabar</p>
        </div>
        <div className="row-gap">
          <button type="button" className={filter === 'all' ? 'primary' : 'secondary'} onClick={() => setFilter('all')}>
            Barchasi
          </button>
          <button
            type="button"
            className={filter === 'unread' ? 'primary' : 'secondary'}
            onClick={() => setFilter('unread')}
          >
            O‘qilmaganlar
          </button>
          <button type="button" className="secondary" onClick={onMarkAllRead}>
            <Icon.CheckCheck size={16} /> Barchasini o‘qildi qilish
          </button>
        </div>
      </div>

      <div className="notif-list">
        {shown.length === 0 ? (
          <div className="empty-state">Bildirishnomalar mavjud emas.</div>
        ) : (
          shown.map((n) => (
            <article
              key={n.id}
              className={`notif-item ${n.is_read ? '' : 'unread'}`}
              onClick={async () => {
                if (!n.is_read) await onMarkRead(n.id);
                if (onOpenComplaint && n.related_complaint_id) {
                  onOpenComplaint(n.related_complaint_id, n.related_approval_id);
                }
              }}
            >
              <div className="soft">
                <Icon.Bell size={18} />
              </div>
              <div className="notif-body">
                <div className="notif-top">
                  <strong>{n.title}</strong>
                  <small>{formatDateTime(n.created_at)}</small>
                </div>
                <p>{n.description}</p>
                {n.related_complaint_id && <span className="notif-link">Bog‘liq murojaatni ko‘rish →</span>}
              </div>
              {!n.is_read && <span className="unread-dot" />}
            </article>
          ))
        )}
      </div>
    </section>
  );
}

export function ProfileView({
  user,
  onUpdated,
  toast,
}: {
  user: AuthUser;
  onUpdated: (u: AuthUser) => void;
  toast: (msg: string) => void;
}) {
  const [fullName, setFullName] = useState(user.full_name);
  const [department, setDepartment] = useState(user.profile?.department || '');
  const [region, setRegion] = useState(user.profile?.region || '');
  const [position, setPosition] = useState(user.profile?.position || '');
  const [saving, setSaving] = useState(false);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await api.updateProfile({
        full_name: fullName,
        ...(user.role === 'REGIONAL_MANAGER' ? { department, region } : {}),
        ...(user.role === 'DIRECTOR' ? { department, position } : {}),
      });
      onUpdated(updated);
      toast('Profil ma’lumotlari saqlandi');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Profilni saqlashda xatolik');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="profile-grid">
      <article className="panel">
        <div className="person">
          <div className="avatar big">
            {user.full_name
              .split(' ')
              .map((x) => x[0])
              .join('')
              .slice(0, 2)
              .toUpperCase()}
          </div>
          <div>
            <h3>{user.full_name}</h3>
            <p>
              @{user.username} · {badge(user.role)}
            </p>
          </div>
        </div>
        <div className="profile-meta">
          <div>
            <span>Rol</span>
            <b>{roleLabel(user.role)}</b>
          </div>
          <div>
            <span>Oxirgi kirish</span>
            <b>{formatDateTime(user.last_login)}</b>
          </div>
          {user.role === 'OPERATOR' && (
            <>
              <div>
                <span>SIP Extension</span>
                <b>{user.profile?.extension || '1001'}</b>
              </div>
              <div>
                <span>Operator o‘rni</span>
                <b>MAX_OPERATOR_SEATS = {user.profile?.max_operator_seats || 1}</b>
              </div>
            </>
          )}
        </div>
      </article>

      <form className="panel profile-form" onSubmit={save}>
        <h3>Shaxsiy ma’lumotlarni tahrirlash</h3>
        <label>
          F.I.Sh.
          <input required value={fullName} onChange={(e) => setFullName(e.target.value)} />
        </label>

        {user.role === 'REGIONAL_MANAGER' && (
          <>
            <label>
              Bo‘lim / Boshqarma
              <input value={department} onChange={(e) => setDepartment(e.target.value)} />
            </label>
            <label>
              Hudud
              <input value={region} onChange={(e) => setRegion(e.target.value)} />
            </label>
          </>
        )}

        {user.role === 'DIRECTOR' && (
          <>
            <label>
              Lavozim
              <input value={position} onChange={(e) => setPosition(e.target.value)} />
            </label>
            <label>
              Bo‘lim
              <input value={department} onChange={(e) => setDepartment(e.target.value)} />
            </label>
          </>
        )}

        <div className="form-actions">
          <button type="submit" className="primary" disabled={saving}>
            {saving ? 'Saqlanmoqda...' : 'O‘zgarishlarni saqlash'}
          </button>
        </div>
      </form>
    </section>
  );
}
