import { displayValue, IdentityFields } from '../components/SharedUI';
import routes from '../routes.json';
import React, { useEffect, useMemo, useState } from 'react';
import * as Icon from 'lucide-react';
import {
  Bar,
  BarChart,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api';
import {
  COMPLAINT_STATUSES,
  NotificationsView,
  PdfButton,
  ProfileView,
  approvalBadgeLabel,
  badge,
  formatDateTime,
  formatDuration,
  roleLabel,
} from '../components/SharedUI';
import type {
  ApprovalDetailPayload,
  ApprovalRequestItem,
  AuthUser,
  CategoryItem,
  ComplaintDetail,
  ComplaintItem,
  DirectorActivity,
  DirectorDashboardData,
  DirectorStatistics,
  DistrictItem,
  NotificationItem,
  OrganizationItem,
  RegionItem,
  RoutingRuleItem,
  RoutingTestResult,
  SystemPolicyItem,
} from '../types';

export const DIRECTOR_NAV: { id: string; path: string; label: string; icon: React.ElementType }[] = [
  { id: 'dashboard', path: routes.director['dashboard'], label: 'Rahbar bosh sahifasi', icon: Icon.LayoutDashboard },
  { id: 'approvals', path: routes.director['approvals'], label: 'Tasdiqlash uchun kelganlar', icon: Icon.ShieldCheck },
  { id: 'complaints', path: routes.director['complaints'], label: 'Barcha murojaatlar', icon: Icon.ClipboardList },
  { id: 'organizations', path: routes.director['organizations'], label: 'Tashkilotlar katalogi', icon: Icon.Building2 },
  { id: 'routing', path: routes.director['routing'], label: 'Yo‘naltirish qoidalari', icon: Icon.GitBranch },
  { id: 'monitoring', path: routes.director['monitoring'], label: 'Murojaatlar monitoringi', icon: Icon.Activity },
  { id: 'activity', path: routes.director['activity'], label: 'Xodimlar faoliyati', icon: Icon.Users },
  { id: 'reports', path: routes.director['reports'], label: 'Hisobotlar va siyosat', icon: Icon.BarChart3 },
  { id: 'notifications', path: routes.director['notifications'], label: 'Bildirishnomalar', icon: Icon.Bell },
  { id: 'profile', path: routes.director['profile'], label: 'Profil', icon: Icon.UserCircle },
];

export function DirectorPortal({
  user,
  onUserUpdated,
  currentPath,
  navigate,
  query,
  notifications,
  onMarkRead,
  onMarkAllRead,
  toast,
  refreshSignal,
}: {
  user: AuthUser;
  onUserUpdated: (u: AuthUser) => void;
  currentPath: string;
  navigate: (path: string) => void;
  query: string;
  notifications: NotificationItem[];
  onMarkRead: (id: string) => Promise<void>;
  onMarkAllRead: () => Promise<void>;
  toast: (msg: string) => void;
  refreshSignal: number;
}) {
  const [dash, setDash] = useState<DirectorDashboardData | null>(null);
  const [stats, setStats] = useState<DirectorStatistics | null>(null);
  const [activity, setActivity] = useState<DirectorActivity | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRequestItem[]>([]);
  const [complaints, setComplaints] = useState<ComplaintItem[]>([]);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [regions, setRegions] = useState<RegionItem[]>([]);
  const [organizations, setOrganizations] = useState<OrganizationItem[]>([]);
  const [rules, setRules] = useState<RoutingRuleItem[]>([]);
  const [policies, setPolicies] = useState<SystemPolicyItem[]>([]);
  const [loading, setLoading] = useState(true);

  const [statusFilter, setStatusFilter] = useState('ALL');
  const [categoryFilter, setCategoryFilter] = useState('ALL');
  const [proposedFilter, setProposedFilter] = useState('ALL');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const [selectedRequestId, setSelectedRequestId] = useState<string | null>(null);
  const [selectedComplaintId, setSelectedComplaintId] = useState<string | null>(null);

  const loadAll = async () => {
    try {
      const [d, st, act, apps, cmps, cats, regs, orgs, ruleRows, polRows] = await Promise.all([
        api.directorDashboard(),
        api.directorStatistics(),
        api.directorActivity(),
        api.directorApprovals({
          status: statusFilter,
          category: categoryFilter,
          proposed_status: proposedFilter,
          date_from: dateFrom,
          date_to: dateTo,
          q: query,
        }),
        api.listComplaints({ page: 1, page_size: 100 }),
        api.listCategories(),
        api.listRegions(),
        api.listOrganizations(),
        api.listRoutingRules(),
        api.listPolicies(),
      ]);
      setDash(d);
      setStats(st);
      setActivity(act);
      setApprovals(apps);
      setComplaints(cmps.items);
      setCategories(cats);
      setRegions(regs);
      setOrganizations(orgs);
      setRules(ruleRows);
      setPolicies(polRows);
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Direktor ma’lumotlarini yuklashda xatolik');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [refreshSignal, statusFilter, categoryFilter, proposedFilter, dateFrom, dateTo, query]);

  const activeTab = useMemo(() => {
    if (currentPath.startsWith('/organizations')) return 'organizations';
    if (currentPath.startsWith('/settings/routing') || currentPath.startsWith('/director/routing')) return 'routing';
    const found = DIRECTOR_NAV.find((n) => currentPath.startsWith(n.path));
    return found?.id || 'dashboard';
  }, [currentPath]);

  if (loading || !dash || !stats) {
    return <div className="loading-box">Rahbar paneli yuklanmoqda...</div>;
  }

  return (
    <>
      {activeTab === 'dashboard' && (
        <DirectorDashboardView
          dash={dash}
          stats={stats}
          approvals={approvals}
          onGoApprovals={() => navigate('/director/approvals')}
          onSelectRequest={(id) => setSelectedRequestId(id)}
        />
      )}

      {activeTab === 'approvals' && (
        <DirectorApprovalCenter
          rows={approvals}
          categories={categories}
          statusFilter={statusFilter}
          setStatusFilter={setStatusFilter}
          categoryFilter={categoryFilter}
          setCategoryFilter={setCategoryFilter}
          proposedFilter={proposedFilter}
          setProposedFilter={setProposedFilter}
          dateFrom={dateFrom}
          setDateFrom={setDateFrom}
          dateTo={dateTo}
          setDateTo={setDateTo}
          onOpenRequest={(id) => setSelectedRequestId(id)}
          toast={toast}
        />
      )}

      {activeTab === 'complaints' && (
        <DirectorComplaintsView
          rows={complaints.filter((c) =>
            `${c.complaint_number} ${c.title} ${c.citizen_name} ${c.category} ${c.status}`
              .toLowerCase()
              .includes(query.toLowerCase())
          )}
          onOpen={(id) => setSelectedComplaintId(id)}
          toast={toast}
        />
      )}

      {activeTab === 'organizations' && (
        <DirectorOrganizationsView
          organizations={organizations}
          regions={regions}
          categories={categories}
          query={query}
          onRefresh={loadAll}
          toast={toast}
        />
      )}

      {activeTab === 'routing' && (
        <DirectorRoutingView
          rules={rules}
          categories={categories}
          regions={regions}
          organizations={organizations}
          onRefresh={loadAll}
          toast={toast}
        />
      )}

      {activeTab === 'monitoring' && (
        <DirectorMonitoringView complaints={complaints} stats={stats} onOpen={(id) => setSelectedComplaintId(id)} />
      )}

      {activeTab === 'activity' && activity && <DirectorActivityView activity={activity} />}

      {activeTab === 'reports' && (
        <DirectorReportsAndPoliciesView
          dash={dash}
          complaints={complaints}
          approvals={approvals}
          policies={policies}
          onRefresh={loadAll}
          toast={toast}
        />
      )}

      {activeTab === 'notifications' && (
        <NotificationsView
          items={notifications}
          onMarkRead={onMarkRead}
          onMarkAllRead={onMarkAllRead}
          onOpenComplaint={(cid, aid) => {
            if (aid) setSelectedRequestId(aid);
            else setSelectedComplaintId(cid);
          }}
        />
      )}

      {activeTab === 'profile' && <ProfileView user={user} onUpdated={onUserUpdated} toast={toast} />}

      {selectedRequestId && (
        <ApprovalDetailWindow
          requestId={selectedRequestId}
          onClose={() => setSelectedRequestId(null)}
          onActionDone={(msg) => {
            toast(msg);
            setSelectedRequestId(null);
            loadAll();
          }}
          onError={toast}
        />
      )}

      {selectedComplaintId && (
        <DirectorComplaintDrawer
          complaintId={selectedComplaintId}
          onClose={() => setSelectedComplaintId(null)}
          onDispatched={(msg) => {
            toast(msg);
            loadAll();
          }}
          onError={toast}
        />
      )}
    </>
  );
}

function DirectorDashboardView({
  dash,
  stats,
  approvals,
  onGoApprovals,
  onSelectRequest,
}: {
  dash: DirectorDashboardData;
  stats: DirectorStatistics;
  approvals: ApprovalRequestItem[];
  onGoApprovals: () => void;
  onSelectRequest: (id: string) => void;
}) {
  const kpis: [string, number, React.ElementType, string][] = [
    ['Jami murojaatlar', dash.total_complaints, Icon.ClipboardList, `Haqiqiy: ${dash.real_complaints_count} · Demo: ${dash.demo_complaints_count}`],
    ['Tasdiqlash kutilmoqda', dash.pending_approvals, Icon.Clock, 'Direktor qarorini kutmoqda'],
    ['Tasdiqlangan murojaatlar', dash.approved_requests, Icon.CheckCircle2, 'Qabul qilingan qaydlar'],
    ['Rad etilgan qaydlar', dash.rejected_requests, Icon.XCircle, 'Qayta ishlashga yuborilgan'],
    ["Ko'rib chiqilayotgan murojaatlar", dash.in_progress_complaints, Icon.Loader, 'Jarayondagi ishlar'],
    ['Hal etilgan murojaatlar', dash.resolved_complaints, Icon.Award, 'Yopilgan murojaatlar'],
  ];

  const colors = ['#2563eb', '#06b6d4', '#8b5cf6', '#f59e0b', '#10b981', '#ef4444'];
  const pendingList = approvals.filter((a) => a.approval_status === 'PENDING_APPROVAL');

  return (
    <section>
      <div className="period-title">
        <p>
          Rahbar boshqaruv ko‘rsatkichlari{' '}
          <span>
            • Ma’lumot manbai: {dash.data_source} (Haqiqiy: {dash.real_complaints_count}, Demo: {dash.demo_complaints_count})
          </span>
        </p>
        <button className="primary" onClick={onGoApprovals}>
          <Icon.ShieldCheck size={16} /> Tasdiqlash markazi ({dash.pending_approvals})
        </button>
      </div>

      <div className="kpis">
        {kpis.map(([label, val, I, sub]) => (
          <article className="kpi" key={label}>
            <div className="kpi-top">
              <span>{label}</span>
              <div className="soft">
                <I size={18} />
              </div>
            </div>
            <strong>{val}</strong>
            <small>{sub}</small>
          </article>
        ))}
      </div>

      <div className="dashboard-grid">
        <article className="panel">
          <div className="panel-head">
            <div>
              <h3>Murojaatlar dinamikasi va hal etish</h3>
              <p>Kunlik murojaatlar soni</p>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={stats.processing_trends}>
              <XAxis dataKey="date" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="total" stroke="#2563eb" strokeWidth={3} name="Jami" />
              <Line type="monotone" dataKey="resolved" stroke="#10b981" strokeWidth={3} name="Hal etilgan" />
            </LineChart>
          </ResponsiveContainer>
        </article>

        <article className="panel">
          <div className="panel-head">
            <div>
              <h3>Tasdiqlash faoliyati</h3>
              <p>Kutilayotgan, tasdiqlangan va rad etilgan so‘rovlar</p>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={stats.approval_activity}>
              <XAxis dataKey="date" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Legend />
              <Bar dataKey="pending" fill="#f59e0b" name="Kutilmoqda" />
              <Bar dataKey="approved" fill="#10b981" name="Tasdiqlangan" />
              <Bar dataKey="rejected" fill="#ef4444" name="Rad etilgan" />
            </BarChart>
          </ResponsiveContainer>
        </article>

        <article className="panel">
          <div className="panel-head">
            <div>
              <h3>Murojaat holatlari</h3>
              <p>Rasmiy holatlar kesimida</p>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={235}>
            <PieChart>
              <Pie data={stats.by_status} dataKey="value" innerRadius={50} outerRadius={82} paddingAngle={3}>
                {stats.by_status.map((entry, idx) => (
                  <Cell key={entry.name} fill={colors[idx % colors.length]} />
                ))}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
          <div className="legend">
            {stats.by_status.map((x, idx) => (
              <span key={x.name}>
                <i style={{ background: colors[idx % colors.length] }} />
                {x.name} ({x.value})
              </span>
            ))}
          </div>
        </article>

        <article className="panel">
          <div className="panel-head">
            <div>
              <h3>Hududiy statistika</h3>
              <p>Viloyat va shaharlar bo‘yicha</p>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={235}>
            <BarChart data={stats.by_region} layout="vertical">
              <XAxis type="number" allowDecimals={false} />
              <YAxis type="category" dataKey="name" width={130} />
              <Tooltip />
              <Bar dataKey="value" fill="#06a9c6" name="Murojaatlar" radius={[0, 6, 6, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </article>
      </div>

      <section className="table-wrap" style={{ marginTop: 16 }}>
        <div className="page-head">
          <div>
            <h2>Tasdiqlash navbatidagi so‘nggi so‘rovlar</h2>
            <p>{pendingList.length} ta ko‘rib chiqish kutilmoqda</p>
          </div>
          <button className="secondary" onClick={onGoApprovals}>
            Barchasini ochish →
          </button>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Murojaat</th>
                <th>Fuqaro</th>
                <th>Tashkilot</th>
                <th>Joriy holat</th>
                <th>Taklif etilgan</th>
                <th>Menejer qaydi</th>
                <th>Amal</th>
              </tr>
            </thead>
            <tbody>
              {pendingList.length === 0 ? (
                <tr>
                  <td colSpan={7} className="empty-state">
                    Tasdiqlash kutilayotgan so‘rovlar mavjud emas.
                  </td>
                </tr>
              ) : (
                pendingList.slice(0, 5).map((r) => (
                  <tr key={r.id} onClick={() => onSelectRequest(r.id)}>
                    <td>
                      <b>{r.complaint_number}</b>
                      <small>{formatDateTime(r.created_at)}</small>
                    </td>
                    <td>{r.citizen_name}</td>
                    <td>{r.primary_organization_name || '—'}</td>
                    <td>{badge(r.current_status)}</td>
                    <td>{badge(r.proposed_status)}</td>
                    <td className="note-cell">{r.manager_note}</td>
                    <td>
                      <button className="primary" onClick={() => onSelectRequest(r.id)}>
                        Ko‘rib chiqish
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </section>
  );
}

function DirectorApprovalCenter({
  rows,
  categories,
  statusFilter,
  setStatusFilter,
  categoryFilter,
  setCategoryFilter,
  proposedFilter,
  setProposedFilter,
  dateFrom,
  setDateFrom,
  dateTo,
  setDateTo,
  onOpenRequest,
  toast,
}: {
  rows: ApprovalRequestItem[];
  categories: CategoryItem[];
  statusFilter: string;
  setStatusFilter: (v: string) => void;
  categoryFilter: string;
  setCategoryFilter: (v: string) => void;
  proposedFilter: string;
  setProposedFilter: (v: string) => void;
  dateFrom: string;
  setDateFrom: (v: string) => void;
  dateTo: string;
  setDateTo: (v: string) => void;
  onOpenRequest: (id: string) => void;
  toast: (m: string) => void;
}) {
  return (
    <section className="table-wrap">
      <div className="page-head">
        <div>
          <h2>Tasdiqlash markazi</h2>
          <p>Hududiy menejer yuborgan barcha murojaatlar, hujjatlar va holat o‘zgarishlari</p>
        </div>
        <div className="row-gap">
          {[
            ['ALL', 'Barchasi'],
            ['PENDING_APPROVAL', 'Kutilmoqda'],
            ['APPROVED', 'Tasdiqlangan'],
            ['REJECTED', 'Rad etilgan'],
            ['RETURNED', 'Qaytarilgan'],
          ].map(([key, label]) => (
            <button key={key} className={statusFilter === key ? 'primary' : 'secondary'} onClick={() => setStatusFilter(key)}>
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="table-tools wrap-tools">
        <select className="inline-select" value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)}>
          <option value="ALL">Barcha kategoriyalar</option>
          {categories.map((c) => (
            <option key={c.id} value={c.name_uz}>
              {c.name_uz}
            </option>
          ))}
        </select>

        <select className="inline-select" value={proposedFilter} onChange={(e) => setProposedFilter(e.target.value)}>
          <option value="ALL">Barcha taklif holatlari</option>
          {COMPLAINT_STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>

        <input type="date" className="inline-input" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        <input type="date" className="inline-input" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        <span>{rows.length} ta so‘rov</span>
      </div>

      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>So‘rov ID</th>
              <th>Murojaat ID</th>
              <th>Fuqaro</th>
              <th>Kategoriya / Tashkilot</th>
              <th>Joriy holat</th>
              <th>Taklif etilgan holat</th>
              <th>Menejer qaydi</th>
              <th>Yuborilgan sana</th>
              <th>Tasdiqlash holati</th>
              <th>Amallar</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={10} className="empty-state">
                  Tanlangan mezonlar bo‘yicha tasdiqlash so‘rovlari topilmadi.
                </td>
              </tr>
            ) : (
              rows.map((r) => (
                <tr key={r.id} onClick={() => onOpenRequest(r.id)}>
                  <td>
                    <code>{r.id.slice(0, 8)}</code>
                  </td>
                  <td>
                    <b>{r.complaint_number}</b>
                  </td>
                  <td>
                    {r.citizen_name}
                    <small>{r.citizen_phone}</small>
                  </td>
                  <td>
                    {r.complaint_category}
                    <small>{r.primary_organization_name || '—'}</small>
                  </td>
                  <td>{badge(r.current_status)}</td>
                  <td>{badge(r.proposed_status)}</td>
                  <td className="note-cell">{r.manager_note}</td>
                  <td>{formatDateTime(r.created_at)}</td>
                  <td>{badge(r.approval_status)}</td>
                  <td>
                    <div className="row-gap" onClick={(e) => e.stopPropagation()}>
                      <button className="primary" onClick={() => onOpenRequest(r.id)}>
                        Ko‘rish
                      </button>
                      <PdfButton complaintId={r.complaint_id} label="PDF" onError={toast} />
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function ApprovalDetailWindow({
  requestId,
  onClose,
  onActionDone,
  onError,
}: {
  requestId: string;
  onClose: () => void;
  onActionDone: (msg: string) => void;
  onError: (m: string) => void;
}) {
  const [data, setData] = useState<ApprovalDetailPayload | null>(null);
  const [fullPassport, setFullPassport] = useState<string | null>(null);
  const [confirmApprove, setConfirmApprove] = useState(false);
  const [reasonModal, setReasonModal] = useState<'reject' | 'return' | null>(null);
  const [reasonText, setReasonText] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setFullPassport(null);
    api
      .directorApprovalDetail(requestId)
      .then(setData)
      .catch((err) => onError(err instanceof Error ? err.message : 'Tafsilotlarni yuklashda xatolik'));
  }, [requestId]);

  const handleApprove = async () => {
    setBusy(true);
    try {
      const res = await api.directorApprove(requestId);
      onActionDone(
        `Murojaat bo'yicha qayd tasdiqlandi. Rasmiy yuborish holati: ${res.dispatch_status || 'READY_FOR_DISPATCH'}`
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Tasdiqlashda xatolik');
    } finally {
      setBusy(false);
      setConfirmApprove(false);
    }
  };

  const handleReasonSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (reasonText.trim().length < 3) {
      onError('Sabab kamida 3 ta belgidan iborat bo‘lishi kerak');
      return;
    }
    setBusy(true);
    try {
      if (reasonModal === 'reject') {
        await api.directorReject(requestId, reasonText.trim());
        onActionDone('Qayd rad etildi. Izoh menejerga yuborildi.');
      } else if (reasonModal === 'return') {
        await api.directorReturn(requestId, reasonText.trim());
        onActionDone('Murojaat qayta ishlash uchun hududiy menejerga qaytarildi.');
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Amalda xatolik');
    } finally {
      setBusy(false);
    }
  };

  const isPending = data?.manager_request.approval_status === 'PENDING_APPROVAL';

  return (
    <div className="overlay" onMouseDown={onClose}>
      <aside className="detail wide-detail" onMouseDown={(e) => e.stopPropagation()}>
        <div className="detail-head">
          <div>
            <span>DIREKTOR TASDIQLASH OYNASI</span>
            <h2>
              {data?.complaint.complaint_number || '...'} · {data ? approvalBadgeLabel(data.manager_request.approval_status) : ''}
            </h2>
          </div>
          <button className="icon" onClick={onClose}>
            <Icon.X />
          </button>
        </div>

        {!data ? (
          <div className="loading-box">Yuklanmoqda...</div>
        ) : (
          <>
            <section className="block">
              <h3>1-BO‘LIM — FUQARO MA'LUMOTLARI</h3>
              <IdentityFields citizen={data.citizen} />
              <div className="kv-grid">
                <div>
                  <small>F.I.Sh.</small>
                  <b>{data.citizen?.full_name || 'Kiritilmagan'}</b>
                </div>
                <div>
                  <small>Telefon raqami</small>
                  <b>{data.citizen?.phone || 'Kiritilmagan'}</b>
                </div>
                <div>
                  <small>Hudud / Tuman / Mahalla</small>
                  <b>
                    {data.citizen?.region || '—'} · {data.citizen?.district || '—'}{' '}
                    {data.citizen?.mahalla ? `· ${data.citizen.mahalla}` : ''}
                  </b>
                </div>
                <div>
                  <small>Pasport / ID</small>
                  <div className="row-gap">
                    <b>{fullPassport || displayValue(data.citizen?.passport_masked)}</b>
                    {data.citizen && !fullPassport && (
                      <button
                        type="button"
                        className="secondary"
                        style={{ padding: '2px 8px', fontSize: 11 }}
                        onClick={async () => {
                          try {
                            const r = await api.getCitizenPassport(data.citizen!.id);
                            setFullPassport(r.passport_number);
                          } catch (err) {
                            onError(err instanceof Error ? err.message : 'Ruxsat yo‘q');
                          }
                        }}
                      >
                        Ko‘rish (audit)
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </section>

            <section className="block">
              <h3>2-BO‘LIM — MUROJAAT VA YO‘NALTIRILGAN TASHKILOT</h3>
              <div className="kv-grid">
                <div>
                  <small>Kategoriya / Subkategoriya</small>
                  <b>
                    {data.complaint.category} {data.complaint.subcategory ? ` / ${data.complaint.subcategory}` : ''}
                  </b>
                </div>
                <div>
                  <small>Mas’ul tashkilot</small>
                  <b>{data.complaint.primary_organization_name || 'Belgilanmagan'}</b>
                </div>
                <div>
                  <small>Muhimlik</small>
                  <div>{badge(data.complaint.priority)}</div>
                </div>
                <div>
                  <small>Joriy rasmiy holat</small>
                  <div>{badge(data.complaint.official_status)}</div>
                </div>
              </div>
              <p>
                <b>{data.complaint.title}</b>
              </p>
              <p className="note">{data.complaint.description}</p>
              {data.complaint.manager_formal_text && (
                <p className="note">
                  <b>Menejer rasmiy xati:</b> {data.complaint.manager_formal_text}
                </p>
              )}
            </section>

            <section className="block">
              <h3>3-BO‘LIM — MENEJER SO‘ROVI</h3>
              <div className="kv-grid">
                <div>
                  <small>Menejer</small>
                  <b>{data.manager_request.manager_name}</b>
                </div>
                <div>
                  <small>Yuborilgan vaqt</small>
                  <b>{formatDateTime(data.manager_request.created_at)}</b>
                </div>
                <div>
                  <small>Avvalgi holat</small>
                  <div>{badge(data.manager_request.current_status)}</div>
                </div>
                <div>
                  <small>Taklif etilgan holat</small>
                  <div>{badge(data.manager_request.proposed_status)}</div>
                </div>
              </div>
              <p className="note">{data.manager_request.manager_note}</p>
              {data.manager_request.rejection_reason && (
                <p className="rejection-box">
                  <b>Sabab:</b> {data.manager_request.rejection_reason}
                </p>
              )}
            </section>

            <section className="block">
              <h3>4-BO‘LIM — HUJJATLAR, ILOVALAR VA AI TAHLILI</h3>
              <div className="pdf-row">
                <PdfButton complaintId={data.complaint.id} label="PDF ni ochish" onError={onError} />
                <small>
                  PDF holati: {data.documents.pdf_status} ({data.documents.items.length} ta versiya)
                </small>
              </div>
              {data.documents.attachments && data.documents.attachments.length > 0 && (
                <div className="modal-list" style={{ marginTop: 8 }}>
                  {data.documents.attachments.map((att) => (
                    <div key={att.id} className="modal-list-item">
                      <span>{att.file_name}</span>
                      <button
                        type="button"
                        className="secondary"
                        onClick={() => api.downloadAttachment(data.complaint.id, att.id, att.file_name)}
                      >
                        Yuklash
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <p>
                <b>AI xulosasi:</b> {data.documents.ai_summary || 'Mavjud emas'}
              </p>
              {data.documents.transcription && (
                <div className="transcript-box">
                  <b>AI suhbat transkripsiyasi:</b>
                  <p className="preline">{data.documents.transcription}</p>
                </div>
              )}
            </section>

            <section className="block">
              <h3>5-BO‘LIM — TARIX VA QAYDLAR</h3>
              {data.history.approval_history.map((h) => (
                <div key={h.id} className="history-item">
                  <div className="row-between">
                    {badge(h.action)}
                    <small>{formatDateTime(h.created_at)}</small>
                  </div>
                  <p>
                    <b>{h.actor_name}</b> · {h.previous_status} → {h.new_status || h.previous_status}
                  </p>
                  {h.comment && <p className="note">{h.comment}</p>}
                </div>
              ))}
            </section>

            {isPending && (
              <div className="director-action-bar">
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => {
                    setReasonText('');
                    setReasonModal('return');
                  }}
                >
                  <Icon.RotateCcw size={15} /> Qayta ishlash uchun qaytarish
                </button>
                <button
                  type="button"
                  className="danger-btn"
                  disabled={busy}
                  onClick={() => {
                    setReasonText('');
                    setReasonModal('reject');
                  }}
                >
                  <Icon.XCircle size={16} /> Rad etish
                </button>
                <button type="button" className="primary" disabled={busy} onClick={() => setConfirmApprove(true)}>
                  <Icon.CheckCircle2 size={16} /> Tasdiqlash
                </button>
              </div>
            )}
          </>
        )}

        {confirmApprove && (
          <div className="overlay center-modal" onMouseDown={() => setConfirmApprove(false)}>
            <div className="form" onMouseDown={(e) => e.stopPropagation()}>
              <h3>Tasdiqlashni tasdiqlang</h3>
              <p>
                Murojaat rasmiy holati <b>{data?.manager_request.proposed_status}</b> holatiga o‘zgartiriladi, yakuniy PDF
                versiyasi yaratiladi va rasmiy yuborish (Dispatch) yozuvi shakllantiriladi. Davom etasizmi?
              </p>
              <div className="form-actions">
                <button type="button" className="secondary" onClick={() => setConfirmApprove(false)}>
                  Bekor qilish
                </button>
                <button type="button" className="primary" disabled={busy} onClick={handleApprove}>
                  {busy ? 'Tasdiqlanmoqda...' : 'Ha, tasdiqlash'}
                </button>
              </div>
            </div>
          </div>
        )}

        {reasonModal && (
          <div className="overlay center-modal" onMouseDown={() => setReasonModal(null)}>
            <form className="form" onSubmit={handleReasonSubmit} onMouseDown={(e) => e.stopPropagation()}>
              <h3>{reasonModal === 'reject' ? 'So‘rovni rad etish' : 'Qayta ishlash uchun qaytarish'}</h3>
              <p>Murojaatning avvalgi hujjat versiyalari saqlab qolinadi. Sababni kiriting:</p>
              <label>
                Sabab / izoh (majburiy)
                <textarea
                  required
                  minLength={3}
                  value={reasonText}
                  onChange={(e) => setReasonText(e.target.value)}
                  placeholder="Kamchiliklar yoki rad etish sababini yozing..."
                />
              </label>
              <div className="form-actions">
                <button type="button" className="secondary" onClick={() => setReasonModal(null)}>
                  Bekor qilish
                </button>
                <button type="submit" className={reasonModal === 'reject' ? 'danger-btn' : 'primary'} disabled={busy}>
                  {busy ? 'Yuborilmoqda...' : 'Tasdiqlash'}
                </button>
              </div>
            </form>
          </div>
        )}
      </aside>
    </div>
  );
}

function DirectorOrganizationsView({
  organizations,
  regions,
  categories,
  query,
  onRefresh,
  toast,
}: {
  organizations: OrganizationItem[];
  regions: RegionItem[];
  categories: CategoryItem[];
  query: string;
  onRefresh: () => Promise<void>;
  toast: (m: string) => void;
}) {
  const [showAdd, setShowAdd] = useState(false);
  const [code, setCode] = useState('');
  const [officialName, setOfficialName] = useState('');
  const [shortName, setShortName] = useState('');
  const [orgType, setOrgType] = useState('Hududiy tashkilot');
  const [regionId, setRegionId] = useState('');
  const [dept, setDept] = useState('');
  const [phone, setPhone] = useState('');
  const [catIds, setCatIds] = useState<string[]>([]);

  const shown = organizations.filter((o) =>
    `${o.official_name} ${o.short_name} ${o.org_type} ${o.region_name}`.toLowerCase().includes(query.toLowerCase())
  );

  const createOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createOrganization({
        code,
        official_name: officialName,
        short_name: shortName,
        org_type: orgType,
        region_id: regionId || null,
        responsible_department: dept,
        phone,
        category_ids: catIds,
        is_demo: false,
      });
      setShowAdd(false);
      toast('Yangi tashkilot qo‘shildi');
      onRefresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Xatolik');
    }
  };

  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Tashkilotlar katalogi</h2>
          <p>{shown.length} ta tashkilot · Faol emas tashkilotlarga avtomatik yo‘naltirish bajarilmaydi</p>
        </div>
        <button className="primary" onClick={() => setShowAdd(true)}>
          <Icon.Plus size={16} /> Tashkilot qo‘shish
        </button>
      </div>
      <div className="citizens">
        {shown.map((o) => (
          <article key={o.id}>
            <div className="row-between">
              <div className="soft">
                <Icon.Building2 size={20} />
              </div>
              <div className="row-gap">
                {o.is_demo && <span className="badge kutilmoqda">DEMO</span>}
                <span className={`badge ${o.is_active ? 'online' : 'offline'}`}>{o.is_active ? 'Faol' : 'Nofaol'}</span>
              </div>
            </div>
            <h3>{o.official_name}</h3>
            <p>
              {o.org_type} · {o.region_name}
            </p>
            <p className="muted">
              {o.responsible_department} · {o.phone}
            </p>
            <button
              className="secondary"
              style={{ marginTop: 10 }}
              onClick={async () => {
                await api.updateOrganization(o.id, { is_active: !o.is_active });
                toast(`${o.short_name}: ${!o.is_active ? 'faollashtirildi' : 'o‘chirildi'}`);
                onRefresh();
              }}
            >
              {o.is_active ? 'Nofaol qilish' : 'Faollashtirish'}
            </button>
          </article>
        ))}
      </div>

      {showAdd && (
        <div className="overlay center-modal" onMouseDown={() => setShowAdd(false)}>
          <form className="form" onSubmit={createOrg} onMouseDown={(e) => e.stopPropagation()}>
            <div className="detail-head">
              <h2>Yangi tashkilot</h2>
              <button type="button" className="icon" onClick={() => setShowAdd(false)}>
                <Icon.X />
              </button>
            </div>
            <label>
              Tashkilot kodi *
              <input required value={code} onChange={(e) => setCode(e.target.value)} placeholder="ORG_CUSTOM_01" />
            </label>
            <label>
              Rasmiy to‘liq nomi *
              <input required value={officialName} onChange={(e) => setOfficialName(e.target.value)} />
            </label>
            <label>
              Qisqa nomi *
              <input required value={shortName} onChange={(e) => setShortName(e.target.value)} />
            </label>
            <label>
              Tashkilot turi
              <select value={orgType} onChange={(e) => setOrgType(e.target.value)}>
                {['Hududiy tashkilot', 'Tuman tashkiloti', 'Shahar tashkiloti', 'Viloyat tashkiloti', 'Markaziy davlat organi', "Xizmat ko'rsatuvchi tashkilot"].map(
                  (t) => (
                    <option key={t}>{t}</option>
                  )
                )}
              </select>
            </label>
            <label>
              Hudud (ixtiyoriy)
              <select value={regionId} onChange={(e) => setRegionId(e.target.value)}>
                <option value="">Respublika bo‘yicha</option>
                {regions.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Mas’ul bo‘lim
              <input value={dept} onChange={(e) => setDept(e.target.value)} />
            </label>
            <label>
              Telefon
              <input value={phone} onChange={(e) => setPhone(e.target.value)} />
            </label>
            <label>
              Kategoriyalar
              <select
                multiple
                value={catIds}
                onChange={(e) => setCatIds(Array.from(e.target.selectedOptions, (o) => o.value))}
              >
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <div className="form-actions">
              <button type="button" className="secondary" onClick={() => setShowAdd(false)}>
                Bekor qilish
              </button>
              <button className="primary">Saqlash</button>
            </div>
          </form>
        </div>
      )}
    </section>
  );
}

function DirectorRoutingView({
  rules,
  categories,
  regions,
  organizations,
  onRefresh,
  toast,
}: {
  rules: RoutingRuleItem[];
  categories: CategoryItem[];
  regions: RegionItem[];
  organizations: OrganizationItem[];
  onRefresh: () => Promise<void>;
  toast: (m: string) => void;
}) {
  const [name, setName] = useState('');
  const [catId, setCatId] = useState('');
  const [subId, setSubId] = useState('');
  const [regId, setRegId] = useState('');
  const [distId, setDistId] = useState('');
  const [districts, setDistricts] = useState<DistrictItem[]>([]);
  const [primaryOrgId, setPrimaryOrgId] = useState('');
  const [fallbackOrgId, setFallbackOrgId] = useState('');
  const [priorityOrder, setPriorityOrder] = useState(50);

  // Test state
  const [testCatId, setTestCatId] = useState('');
  const [testSubId, setTestSubId] = useState('');
  const [testRegId, setTestRegId] = useState('');
  const [testDistId, setTestDistId] = useState('');
  const [testDistricts, setTestDistricts] = useState<DistrictItem[]>([]);
  const [testResult, setTestResult] = useState<RoutingTestResult | null>(null);

  useEffect(() => {
    setDistId('');
    if (!regId) {
      setDistricts([]);
      return;
    }
    api.listDistricts(regId).then(setDistricts).catch(() => setDistricts([]));
  }, [regId]);

  useEffect(() => {
    setTestDistId('');
    if (!testRegId) {
      setTestDistricts([]);
      return;
    }
    api.listDistricts(testRegId).then(setTestDistricts).catch(() => setTestDistricts([]));
  }, [testRegId]);

  const subs = categories.find((c) => c.id === catId)?.subcategories || [];
  const testSubs = categories.find((c) => c.id === testCatId)?.subcategories || [];

  const createRule = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createRoutingRule({
        name,
        category_id: catId || null,
        subcategory_id: subId || null,
        region_id: regId || null,
        district_id: distId || null,
        primary_organization_id: primaryOrgId,
        fallback_organization_id: fallbackOrgId || null,
        priority_order: priorityOrder,
      });
      setName('');
      toast('Yo‘naltirish qoidasi yaratildi');
      onRefresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Xatolik');
    }
  };

  const runTest = async () => {
    try {
      const res = await api.testRouting({
        category_id: testCatId || null,
        subcategory_id: testSubId || null,
        region_id: testRegId || null,
        district_id: testDistId || null,
      });
      setTestResult(res);
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Sinov xatosi');
    }
  };

  return (
    <section>
      <div className="dashboard-grid">
        <form className="panel" onSubmit={createRule}>
          <h3>Yangi yo‘naltirish qoidasi</h3>
          <p>Ustuvorlik: 1) Subkat+Viloyat+Tuman → 2) Kat+Viloyat+Tuman → 3) Subkat+Viloyat → 4) Kat+Viloyat → 5) Markaziy zaxira</p>
          <div className="kv-grid">
            <label className="field-label">
              Qoida nomi *
              <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Masalan: Zangiota suv qoidasi" />
            </label>
            <label className="field-label">
              Ustuvorlik tartibi (kichik = birinchi)
              <input type="number" value={priorityOrder} onChange={(e) => setPriorityOrder(Number(e.target.value))} />
            </label>
            <label className="field-label">
              Kategoriya
              <select
                value={catId}
                onChange={(e) => {
                  setCatId(e.target.value);
                  setSubId('');
                }}
              >
                <option value="">Barchasi</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label className="field-label">
              Subkategoriya
              <select value={subId} disabled={!catId} onChange={(e) => setSubId(e.target.value)}>
                <option value="">Barchasi</option>
                {subs.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label className="field-label">
              Viloyat
              <select value={regId} onChange={(e) => setRegId(e.target.value)}>
                <option value="">Barcha hududlar</option>
                {regions.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label className="field-label">
              Tuman
              <select value={distId} disabled={!regId} onChange={(e) => setDistId(e.target.value)}>
                <option value="">Barcha tumanlar</option>
                {districts.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label className="field-label">
              Asosiy tashkilot *
              <select required value={primaryOrgId} onChange={(e) => setPrimaryOrgId(e.target.value)}>
                <option value="">Tanlang...</option>
                {organizations.filter((o) => o.is_active).map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.short_name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field-label">
              Zaxira tashkilot
              <select value={fallbackOrgId} onChange={(e) => setFallbackOrgId(e.target.value)}>
                <option value="">Yo‘q</option>
                {organizations.filter((o) => o.is_active).map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.short_name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <button type="submit" className="primary" style={{ marginTop: 10 }}>
            Qoida qo‘shish
          </button>
        </form>

        <article className="panel">
          <h3>Yo‘naltirish qoidalarini sinash (Routing Test)</h3>
          <p>Kategoriya va hudud bo‘yicha qaysi tashkilot tanlanishini tekshiring</p>
          <div className="kv-grid">
            <label className="field-label">
              Kategoriya
              <select
                value={testCatId}
                onChange={(e) => {
                  setTestCatId(e.target.value);
                  setTestSubId('');
                }}
              >
                <option value="">Tanlang...</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label className="field-label">
              Subkategoriya
              <select value={testSubId} disabled={!testCatId} onChange={(e) => setTestSubId(e.target.value)}>
                <option value="">Tanlang...</option>
                {testSubs.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label className="field-label">
              Viloyat
              <select value={testRegId} onChange={(e) => setTestRegId(e.target.value)}>
                <option value="">Tanlang...</option>
                {regions.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name_uz}
                  </option>
                ))}
              </select>
            </label>
            <label className="field-label">
              Tuman
              <select value={testDistId} disabled={!testRegId} onChange={(e) => setTestDistId(e.target.value)}>
                <option value="">Tanlang...</option>
                {testDistricts.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name_uz}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <button type="button" className="primary" style={{ marginTop: 10 }} onClick={runTest}>
            <Icon.Play size={15} /> Yo‘naltirishni sinash
          </button>
          {testResult && (
            <div className="status-summary-box" style={{ marginTop: 12 }}>
              <div className="row-between">
                {badge(testResult.routing_status)}
                <small>{testResult.tier}-daraja</small>
              </div>
              <p>
                <b>Natija:</b> {testResult.primary_organization_name || 'Qo‘lda tekshirish kerak'}
              </p>
              <p className="muted">{testResult.explanation}</p>
            </div>
          )}
        </article>
      </div>

      <section className="table-wrap" style={{ marginTop: 16 }}>
        <div className="page-head">
          <div>
            <h2>Faol va nofaol yo‘naltirish qoidalari ({rules.length})</h2>
          </div>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Tartib</th>
                <th>Qoida</th>
                <th>Kategoriya / Subkategoriya</th>
                <th>Hudud</th>
                <th>Asosiy tashkilot</th>
                <th>Holat</th>
                <th>Amal</th>
              </tr>
            </thead>
            <tbody>
              {rules.map((r) => (
                <tr key={r.id}>
                  <td>
                    <b>#{r.priority_order}</b>
                  </td>
                  <td>{r.name}</td>
                  <td>
                    {r.category_name}
                    <small>{r.subcategory_name}</small>
                  </td>
                  <td>
                    {r.region_name}
                    <small>{r.district_name}</small>
                  </td>
                  <td>{r.primary_organization_name}</td>
                  <td>
                    <span className={`badge ${r.is_active ? 'online' : 'offline'}`}>{r.is_active ? 'Faol' : 'O‘chiq'}</span>
                  </td>
                  <td>
                    <button
                      className="secondary"
                      onClick={async () => {
                        await api.updateRoutingRule(r.id, { is_active: !r.is_active });
                        toast(`Qoida ${!r.is_active ? 'yoqildi' : 'o‘chirildi'}`);
                        onRefresh();
                      }}
                    >
                      {r.is_active ? 'O‘chirish' : 'Yoqish'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </section>
  );
}

function DirectorComplaintsView({
  rows,
  onOpen,
  toast,
}: {
  rows: ComplaintItem[];
  onOpen: (id: string) => void;
  toast: (m: string) => void;
}) {
  return (
    <section className="table-wrap">
      <div className="page-head">
        <div>
          <h2>Barcha murojaatlar</h2>
          <p>{rows.length} ta murojaat (nazorat va rasmiy yuborish holatlari)</p>
        </div>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Raqam</th>
              <th>Fuqaro</th>
              <th>Mavzu</th>
              <th>Kategoriya</th>
              <th>Tashkilot</th>
              <th>Rasmiy holat</th>
              <th>Yuborish (Dispatch)</th>
              <th>PDF</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id} onClick={() => onOpen(c.id)}>
                <td>
                  <b>{c.complaint_number}</b>
                </td>
                <td>
                  {c.citizen_name}
                  <small>{c.citizen_region}</small>
                </td>
                <td>{c.title}</td>
                <td>{c.category}</td>
                <td>{c.primary_organization_name}</td>
                <td>{badge(c.status)}</td>
                <td>{badge(c.dispatch_status)}</td>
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

function DirectorMonitoringView({
  complaints,
  stats,
  onOpen,
}: {
  complaints: ComplaintItem[];
  stats: DirectorStatistics;
  onOpen: (id: string) => void;
}) {
  const highPriority = complaints.filter((c) => ['Yuqori', 'Shoshilinch'].includes(c.priority) && c.status !== 'Hal etildi');

  return (
    <section>
      <div className="dashboard-grid">
        <article className="panel">
          <h3>Kategoriyalar kesimida murojaatlar</h3>
          <ResponsiveContainer width="100%" height={245}>
            <BarChart data={stats.by_category}>
              <XAxis dataKey="name" hide />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="value" fill="#1d62c5" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </article>

        <article className="panel">
          <h3>Tezkor nazorat talab qiladigan murojaatlar ({highPriority.length})</h3>
          <div className="activity">
            {highPriority.slice(0, 6).map((c) => (
              <div key={c.id} className="clickable-row" onClick={() => onOpen(c.id)}>
                <span>{c.complaint_number}</span>
                <b>{c.citizen_name}</b>
                {badge(c.priority)}
                {badge(c.status)}
              </div>
            ))}
          </div>
        </article>
      </div>
    </section>
  );
}

function DirectorActivityView({ activity }: { activity: DirectorActivity }) {
  return (
    <section>
      <div className="citizens">
        {activity.staff.map((s) => (
          <article key={s.user_id}>
            <div className="row-between">
              <h3>{s.full_name}</h3>
              {badge(s.role)}
            </div>
            <p className="muted">
              {roleLabel(s.role)} · Oxirgi kirish: {formatDateTime(s.last_login)}
            </p>
            {s.role === 'REGIONAL_MANAGER' && (
              <div>
                <span>
                  {s.submitted_requests || 0}
                  <small>Yuborilgan</small>
                </span>
                <span>
                  {s.approved_requests || 0}
                  <small>Tasdiqlangan</small>
                </span>
                <span>
                  {s.rejected_requests || 0}
                  <small>Rad etilgan</small>
                </span>
              </div>
            )}
            {s.role === 'OPERATOR' && (
              <div>
                <span>
                  {s.handled_calls || 0}
                  <small>Qo‘ng‘iroqlar</small>
                </span>
                <span>
                  {s.completed_calls || 0}
                  <small>Yakunlangan</small>
                </span>
                <span>
                  {formatDuration(s.avg_handling_seconds || 0)}
                  <small>O‘rtacha vaqt</small>
                </span>
              </div>
            )}
            {s.role === 'DIRECTOR' && (
              <div>
                <span>
                  {s.reviewed_requests || 0}
                  <small>Ko‘rib chiqilgan</small>
                </span>
                <span>
                  {s.approved_count || 0}
                  <small>Tasdiqlangan</small>
                </span>
                <span>
                  {s.rejected_count || 0}
                  <small>Rad etilgan</small>
                </span>
              </div>
            )}
          </article>
        ))}
      </div>

      <section className="table-wrap" style={{ marginTop: 16 }}>
        <div className="page-head">
          <div>
            <h2>So‘nggi tasdiqlash va audit jurnali</h2>
            <p>Barcha harakatlar PostgreSQL audit jurnalida saqlanadi</p>
          </div>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Vaqt</th>
                <th>Murojaat</th>
                <th>Amal</th>
                <th>Ijrochi</th>
                <th>O‘zgarish</th>
                <th>Izoh</th>
              </tr>
            </thead>
            <tbody>
              {activity.recent_approval_history.map((h) => (
                <tr key={h.id}>
                  <td>{formatDateTime(h.created_at)}</td>
                  <td>
                    <b>{h.complaint_number}</b>
                  </td>
                  <td>{badge(h.action)}</td>
                  <td>{h.actor_name}</td>
                  <td>
                    {h.previous_status} → {h.new_status || h.previous_status}
                  </td>
                  <td className="note-cell">{h.comment}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </section>
  );
}

function DirectorReportsAndPoliciesView({
  dash,
  complaints,
  approvals,
  policies,
  onRefresh,
  toast,
}: {
  dash: DirectorDashboardData;
  complaints: ComplaintItem[];
  approvals: ApprovalRequestItem[];
  policies: SystemPolicyItem[];
  onRefresh: () => Promise<void>;
  toast: (m: string) => void;
}) {
  const exportJsonCsv = (name: string, rows: unknown[]) => {
    const arr = rows as Record<string, unknown>[];
    if (!arr.length) {
      toast('Eksport uchun ma’lumot topilmadi');
      return;
    }
    const keys = Object.keys(arr[0]);
    const csv = [keys.join(','), ...arr.map((r) => keys.map((k) => `"${String(r[k] ?? '').replaceAll('"', '""')}"`).join(','))].join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8;' }));
    a.download = name;
    a.click();
    toast(`${name} yuklab olindi`);
  };

  return (
    <section>
      <div className="reports">
        {[
          ['Jami murojaatlar', 'Barcha murojaatlar reestri', dash.total_complaints, () => exportJsonCsv('barcha-murojaatlar.csv', complaints)],
          ['Tasdiqlash so‘rovlari', 'Menejer takliflari va qarorlar', approvals.length, () => exportJsonCsv('tasdiqlash-tarixi.csv', approvals)],
          ['Tasdiqlanganlar', 'Direktor tasdig‘idan o‘tganlar', dash.approved_requests, () => exportJsonCsv('tasdiqlanganlar.csv', approvals.filter((a) => a.approval_status === 'APPROVED'))],
          ['Rad etilganlar', 'Rad etilgan so‘rovlar sabablari', dash.rejected_requests, () => exportJsonCsv('rad-etilganlar.csv', approvals.filter((a) => a.approval_status === 'REJECTED'))],
        ].map(([title, sub, count, fn]) => (
          <article key={String(title)}>
            <div className="soft">
              <Icon.FileSpreadsheet size={21} />
            </div>
            <h3>{String(title)}</h3>
            <p>{String(sub)}</p>
            <strong>{String(count)}</strong>
            <button className="secondary" onClick={fn as () => void}>
              CSV yuklash <Icon.Download size={14} />
            </button>
          </article>
        ))}
      </div>

      <section className="settings" style={{ marginTop: 22 }}>
        <div className="page-head">
          <div>
            <h2>Shaxsiy ma’lumotlar va tizim siyosati</h2>
            <p>Pasport raqami majburiyligi, ma’lumot saqlash muddati va AI chegarasi</p>
          </div>
        </div>
        {policies.map((p) => (
          <article key={p.key}>
            <div className="soft">
              <Icon.Lock size={20} />
            </div>
            <div>
              <h3>{p.key}</h3>
              <p>{p.description}</p>
            </div>
            {p.key === 'require_passport_number' ? (
              <button
                className={p.value === 'true' ? 'switch on' : 'switch'}
                onClick={async () => {
                  await api.updatePolicy(p.key, p.value === 'true' ? 'false' : 'true');
                  toast('Pasport siyosati yangilandi');
                  onRefresh();
                }}
              >
                <i />
              </button>
            ) : (
              <span className="badge yangi">{p.value}</span>
            )}
          </article>
        ))}
      </section>
    </section>
  );
}

function DirectorComplaintDrawer({
  complaintId,
  onClose,
  onDispatched,
  onError,
}: {
  complaintId: string;
  onClose: () => void;
  onDispatched: (m: string) => void;
  onError: (m: string) => void;
}) {
  const [detail, setDetail] = useState<ComplaintDetail | null>(null);
  const [dispatchInfo, setDispatchInfo] = useState<{
    dispatch_status: string;
    edo_configured: boolean;
    cabinet_configured: boolean;
  } | null>(null);
  const [destSystem, setDestSystem] = useState('EDO_IJRO_UZ');
  const [manualRegNum, setManualRegNum] = useState('');
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const [d, ds] = await Promise.all([api.getComplaint(complaintId), api.getDispatchStatus(complaintId)]);
      setDetail(d);
      setDispatchInfo(ds);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Yuklashda xatolik');
    }
  };

  useEffect(() => {
    load();
  }, [complaintId]);

  const isApproved = detail?.approval_requests.some((r) => r.approval_status === 'APPROVED');

  return (
    <div className="overlay" onMouseDown={onClose}>
      <aside className="detail wide-detail" onMouseDown={(e) => e.stopPropagation()}>
        <div className="detail-head">
          <div>
            <span>DIREKTOR KO‘RISHI VA RASMIY YUBORISH</span>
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
                <p>
                  {detail.citizen_phone} · {detail.citizen_region} {detail.citizen_district}
                </p>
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
              <p>{detail.original_complaint_text}</p>
              <div className="tags">
                {badge(detail.status)}
                {badge(detail.category)}
                {badge(detail.priority)}
                {badge(detail.dispatch_status)}
              </div>
              <p>
                <b>Mas’ul tashkilot:</b> {detail.primary_organization?.official_name || 'Belgilanmagan'}
              </p>
              <div className="pdf-row">
                <PdfButton complaintId={detail.id} label="PDF ni ochish" onError={onError} />
              </div>
            </section>

            <section className="block">
              <h3>Rasmiy yuborish (EDO.IJRO.UZ / cabinetpm2.gov.uz)</h3>
              <p className="muted">
                EDO.IJRO.UZ: {dispatchInfo?.edo_configured ? 'Ulangan' : 'Sozlanmagan'} · cabinetpm2.gov.uz:{' '}
                {dispatchInfo?.cabinet_configured ? 'Ulangan' : 'Sozlanmagan'}
              </p>
              {!isApproved ? (
                <p className="hint-text">Faqat direktor tasdiqlagan murojaat rasmiy yuborishga tayyorlanishi mumkin.</p>
              ) : (
                <>
                  <div className="kv-grid">
                    <label className="field-label">
                      Maqsadli tizim
                      <select value={destSystem} onChange={(e) => setDestSystem(e.target.value)}>
                        <option value="EDO_IJRO_UZ">EDO.IJRO.UZ</option>
                        <option value="CABINET_PM2">cabinetpm2.gov.uz</option>
                      </select>
                    </label>
                    <label className="field-label">
                      Qo‘lda yuborilgan ro‘yxatga olish raqami
                      <input
                        value={manualRegNum}
                        onChange={(e) => setManualRegNum(e.target.value)}
                        placeholder="Masalan: EDO-2026-88412"
                      />
                    </label>
                  </div>
                  <div className="row-gap">
                    <button
                      type="button"
                      className="secondary"
                      disabled={busy}
                      onClick={async () => {
                        setBusy(true);
                        try {
                          const res = await api.dispatchComplaint(detail.id, {
                            destination_system: destSystem,
                            mode: 'prepare',
                          });
                          await load();
                          onDispatched(`Yuborish holati: ${res.transmission_status}`);
                        } catch (err) {
                          onError(err instanceof Error ? err.message : 'Xatolik');
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      Yuborishni tekshirish / tayyorlash
                    </button>
                    <button
                      type="button"
                      className="primary"
                      disabled={busy || !manualRegNum.trim()}
                      onClick={async () => {
                        setBusy(true);
                        try {
                          const res = await api.dispatchComplaint(detail.id, {
                            destination_system: destSystem,
                            mode: 'manual_confirm',
                            manual_registration_number: manualRegNum.trim(),
                          });
                          await load();
                          onDispatched(`Rasmiy yuborish tasdiqlandi (${res.external_registration_number})`);
                        } catch (err) {
                          onError(err instanceof Error ? err.message : 'Xatolik');
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      Qo‘lda yuborilganini tasdiqlash
                    </button>
                  </div>
                </>
              )}

              {detail.dispatches.length > 0 && (
                <div className="modal-list" style={{ marginTop: 10 }}>
                  {detail.dispatches.map((dp) => (
                    <div key={dp.id} className="approval-card">
                      <div className="row-between">
                        {badge(dp.transmission_status)}
                        <small>{formatDateTime(dp.created_at)}</small>
                      </div>
                      <p>
                        Tizim: <b>{dp.destination_system}</b>{' '}
                        {dp.external_registration_number ? `· Raqam: ${dp.external_registration_number}` : ''}
                      </p>
                      {dp.response_payload && <p className="note">{dp.response_payload}</p>}
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="block">
              <h3>Tasdiqlash tarixi</h3>
              {detail.approval_requests.length === 0 ? (
                <p className="muted">So‘rovlar yo‘q.</p>
              ) : (
                detail.approval_requests.map((r) => (
                  <div key={r.id} className="approval-card">
                    <div className="row-between">
                      {badge(r.approval_status)}
                      <small>{formatDateTime(r.created_at)}</small>
                    </div>
                    <p>
                      {r.current_status} → <b>{r.proposed_status}</b>
                    </p>
                    <p className="note">{r.manager_note}</p>
                    {r.rejection_reason && (
                      <p className="rejection-box">
                        <b>Sabab:</b> {r.rejection_reason}
                      </p>
                    )}
                  </div>
                ))
              )}
            </section>
          </>
        )}
      </aside>
    </div>
  );
}
