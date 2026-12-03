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
import { api, type ComplaintQueryParams } from '../api';
import { AICallIntakeModal } from '../components/AICallIntakeModal';
import { ComplaintFormModal } from '../components/ComplaintFormModal';
import {
  COMPLAINT_STATUSES,
  NotificationsView,
  PRIORITY_OPTIONS,
  PdfButton,
  ProfileView,
  approvalBadgeLabel,
  badge,
  formatDateTime,
  formatDuration,
} from '../components/SharedUI';
import type {
  ApprovalRequestItem,
  AuthUser,
  CallItem,
  CategoryItem,
  CitizenItem,
  ComplaintDetail,
  ComplaintItem,
  ComplaintKpis,
  DistrictItem,
  MahallaItem,
  NotificationItem,
  OrganizationItem,
  RegionItem,
  SystemPolicyItem,
} from '../types';

export const MANAGER_NAV: { id: string; path: string; label: string; icon: React.ElementType }[] = [
  { id: 'dashboard', path: routes.manager['dashboard'], label: 'Bosh sahifa', icon: Icon.LayoutDashboard },
  { id: 'calls', path: routes.manager['calls'], label: 'Qo‘ng‘iroqlar', icon: Icon.PhoneCall },
  { id: 'complaints', path: routes.manager['complaints'], label: 'Murojaatlar', icon: Icon.ClipboardList },
  { id: 'approvals', path: routes.manager['approvals'], label: 'Tasdiqlash so‘rovlari', icon: Icon.FileCheck2 },
  { id: 'citizens', path: routes.manager['citizens'], label: 'Fuqarolar', icon: Icon.Users },
  { id: 'ai', path: routes.manager['ai'], label: 'AI tahlil', icon: Icon.Sparkles },
  { id: 'operators', path: routes.manager['operators'], label: 'Operatorlar', icon: Icon.Headphones },
  { id: 'legal', path: routes.manager['legal'], label: 'Qonunchilik bazasi', icon: Icon.Scale },
  { id: 'organizations', path: routes.manager['organizations'], label: 'Tashkilotlar', icon: Icon.Building2 },
  { id: 'reports', path: routes.manager['reports'], label: 'Hisobotlar', icon: Icon.BarChart3 },
  { id: 'notifications', path: routes.manager['notifications'], label: 'Bildirishnomalar', icon: Icon.Bell },
  { id: 'settings', path: routes.manager['settings'], label: 'Sozlamalar', icon: Icon.Settings },
  { id: 'profile', path: routes.manager['profile'], label: 'Profil', icon: Icon.UserCircle },
];

const LEGAL_ARTICLES = [
  {
    code: '4-modda',
    title: 'Iste’molchilarning asosiy huquqlari',
    category: 'Savdo, umumiy ovqatlanish va turizm',
    summary: 'Tovar (ish, xizmat) haqida to‘g‘ri va to‘liq ma’lumot olish, xavfsiz mahsulot xarid qilish va nuqsonli tovarni almashtirish huquqi.',
  },
  {
    code: '13-modda',
    title: 'Nuqsonli tovar sotilganda iste’molchi huquqlari',
    category: 'Savdo, umumiy ovqatlanish va turizm',
    summary: '14 kun ichida nuqsonli tovarni almashtirish, bepul ta’mirlash yoki to‘langan summani to‘liq qaytarish talabi.',
  },
  {
    code: '19-modda',
    title: 'Xizmat ko‘rsatish muddatlarini buzish oqibatlari',
    category: 'Kommunal xo‘jalik, qurilish va transport',
    summary: 'Belgilangan muddatda xizmat ko‘rsatilmaganda iste’molchi jarima (penya) va zararni qoplashni talab qilishga haqli.',
  },
  {
    code: '21-modda',
    title: 'Moliyaviy va bank xizmatlarida shaffoflik',
    category: 'Ijtimoiy va moliyaviy xizmatlar, aloqa',
    summary: 'Mijoz roziligisiz qo‘shimcha komissiya, sug‘urta yoki pullik xizmatlarni ulash taqiqlanadi.',
  },
  {
    code: '29-modda',
    title: 'Reklama to‘g‘risidagi qonunchilik talablari',
    category: 'Reklama',
    summary: 'Chalg‘ituvchi, noto‘g‘ri yoki ishonchsiz reklama tarqatish qonun bilan taqiqlanadi.',
  },
];

const DEFAULT_FILTER: ComplaintQueryParams = {
  page: 1,
  page_size: 12,
  date_preset: '',
  date_from: '',
  date_to: '',
  region_id: 'ALL',
  district_id: 'ALL',
  category_id: 'ALL',
  subcategory_id: 'ALL',
  organization_id: 'ALL',
  status: 'ALL',
  priority: 'ALL',
  assignment_status: 'ALL',
  approval_status: 'ALL',
  q: '',
  sort_by: 'created_at',
  sort_dir: 'desc',
};

export function ManagerPortal({
  user,
  onUserUpdated,
  currentPath,
  query,
  dark,
  setDark,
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
  dark: boolean;
  setDark: (d: boolean) => void;
  notifications: NotificationItem[];
  onMarkRead: (id: string) => Promise<void>;
  onMarkAllRead: () => Promise<void>;
  toast: (msg: string) => void;
  refreshSignal: number;
}) {
  const [complaints, setComplaints] = useState<ComplaintItem[]>([]);
  const [totalComplaints, setTotalComplaints] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [kpis, setKpis] = useState<ComplaintKpis>({
    total_complaints: 0,
    today_complaints: 0,
    new_complaints: 0,
    ai_classified: 0,
    routed_to_org: 0,
    pending_approval: 0,
    in_progress: 0,
    resolved: 0,
  });
  const [filters, setFilters] = useState<ComplaintQueryParams>(DEFAULT_FILTER);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [regions, setRegions] = useState<RegionItem[]>([]);
  const [organizations, setOrganizations] = useState<OrganizationItem[]>([]);
  const [policies, setPolicies] = useState<SystemPolicyItem[]>([]);
  const [calls, setCalls] = useState<CallItem[]>([]);
  const [citizens, setCitizens] = useState<CitizenItem[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRequestItem[]>([]);
  const [operatorInfo, setOperatorInfo] = useState<{
    name: string;
    extension: string;
    status: string;
    waiting_count: number;
    max_operator_seats: number;
    telephony_mode: string;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [period, setPeriod] = useState('7 kun');
  const [selectedComplaintId, setSelectedComplaintId] = useState<string | null>(null);
  const [selectedCall, setSelectedCall] = useState<CallItem | null>(null);
  const [selectedCitizen, setSelectedCitizen] = useState<CitizenItem | null>(null);
  const [modal, setModal] = useState<'complaint' | 'citizen' | 'ai-intake' | null>(null);

  const loadComplaintsOnly = async (params: ComplaintQueryParams) => {
    const pageData = await api.listComplaints({
      ...params,
      q: params.q || query || undefined,
    });
    setComplaints(pageData.items);
    setTotalComplaints(pageData.total);
    setTotalPages(pageData.total_pages);
    setKpis(pageData.kpis);
  };

  const loadAll = async () => {
    try {
      const [cmpPage, callRows, citRows, appRows, opInfo, catRows, regRows, orgRows, polRows] = await Promise.all([
        api.listComplaints({ ...filters, q: filters.q || query || undefined }),
        api.listCalls(),
        api.listCitizens(),
        api.listManagerApprovals(),
        api.operatorMe(),
        api.listCategories(),
        api.listRegions(),
        api.listOrganizations(),
        api.listPolicies(),
      ]);
      setComplaints(cmpPage.items);
      setTotalComplaints(cmpPage.total);
      setTotalPages(cmpPage.total_pages);
      setKpis(cmpPage.kpis);
      setCalls(callRows);
      setCitizens(citRows);
      setApprovals(appRows);
      setOperatorInfo(opInfo);
      setCategories(catRows);
      setRegions(regRows);
      setOrganizations(orgRows);
      setPolicies(polRows);
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Ma’lumotlarni yuklashda xatolik');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [refreshSignal]);

  useEffect(() => {
    if (!loading) {
      loadComplaintsOnly(filters).catch(() => {});
    }
  }, [filters, query]);

  const activeTab = useMemo(() => {
    if (currentPath.startsWith('/organizations')) return 'organizations';
    const found = MANAGER_NAV.find((n) => currentPath.startsWith(n.path));
    return found?.id || 'dashboard';
  }, [currentPath]);

  const requirePassport = policies.find((p) => p.key === 'require_passport_number')?.value === 'true';

  if (loading) {
    return <div className="loading-box">Ma’lumotlar yuklanmoqda...</div>;
  }

  return (
    <>
      {activeTab === 'dashboard' && (
        <ManagerDashboard
          complaints={complaints}
          kpis={kpis}
          calls={calls}
          period={period}
          setPeriod={setPeriod}
          onSelectComplaint={(id) => setSelectedComplaintId(id)}
          onSelectCall={(c) => setSelectedCall(c)}
          onOpenIntake={() => setModal('ai-intake')}
          toast={toast}
        />
      )}

      {activeTab === 'complaints' && (
        <ComplaintsWorkspace
          rows={complaints}
          total={totalComplaints}
          totalPages={totalPages}
          kpis={kpis}
          filters={filters}
          setFilters={setFilters}
          categories={categories}
          regions={regions}
          organizations={organizations}
          onSelect={(c) => setSelectedComplaintId(c.id)}
          onAdd={() => setModal('complaint')}
          onOpenIntake={() => setModal('ai-intake')}
          onReload={() => loadComplaintsOnly(filters)}
          toast={toast}
        />
      )}

      {activeTab === 'calls' && (
        <CallsSection
          rows={calls.filter((x) =>
            `${x.id} ${x.caller_name} ${x.caller_phone} ${x.complaint_number || ''}`.toLowerCase().includes(query.toLowerCase())
          )}
          onSelect={(c) => setSelectedCall(c)}
          onOpenIntake={() => setModal('ai-intake')}
          toast={toast}
        />
      )}

      {activeTab === 'approvals' && (
        <ManagerApprovalsSection
          rows={approvals}
          onOpenComplaint={(cid) => setSelectedComplaintId(cid)}
          onCancel={async (reqId) => {
            try {
              await api.cancelManagerApproval(reqId);
              toast('Tasdiqlash so‘rovi bekor qilindi');
              loadAll();
            } catch (err) {
              toast(err instanceof Error ? err.message : 'Bekor qilishda xatolik');
            }
          }}
        />
      )}

      {activeTab === 'citizens' && (
        <CitizensSection
          rows={citizens.filter((x) => `${x.full_name} ${x.phone} ${x.region} ${x.district}`.toLowerCase().includes(query.toLowerCase()))}
          onAdd={() => setModal('citizen')}
          onViewProfile={(c) => setSelectedCitizen(c)}
        />
      )}

      {activeTab === 'ai' && (
        <ManagerAIView
          complaints={complaints}
          categories={categories}
          onSelect={(id) => setSelectedComplaintId(id)}
          onOpenIntake={() => setModal('ai-intake')}
        />
      )}

      {activeTab === 'operators' && (
        <ManagerOperatorMonitor
          operatorInfo={operatorInfo}
          calls={calls}
          kpis={kpis}
          onSimulateCall={async () => {
            try {
              const res = await api.simulateIncomingHandoff();
              toast(`AI qo‘ng‘iroq simulyatsiyasi: ${res.complaint_number} (${res.status})`);
              loadAll();
            } catch (err) {
              toast(err instanceof Error ? err.message : 'Simulyatsiya xatosi');
            }
          }}
        />
      )}

      {activeTab === 'legal' && <LegalDatabaseView query={query} categories={categories} />}

      {activeTab === 'organizations' && (
        <OrganizationsDirectoryView organizations={organizations} query={query} />
      )}

      {activeTab === 'reports' && <ManagerReportsView complaints={complaints} calls={calls} kpis={kpis} toast={toast} />}

      {activeTab === 'notifications' && (
        <NotificationsView
          items={notifications}
          onMarkRead={onMarkRead}
          onMarkAllRead={onMarkAllRead}
          onOpenComplaint={(cid) => setSelectedComplaintId(cid)}
        />
      )}

      {activeTab === 'settings' && <ManagerSettingsView dark={dark} setDark={setDark} policies={policies} toast={toast} />}

      {activeTab === 'profile' && <ProfileView user={user} onUpdated={onUserUpdated} toast={toast} />}

      {selectedComplaintId && (
        <ComplaintReviewDrawer
          complaintId={selectedComplaintId}
          categories={categories}
          regions={regions}
          organizations={organizations}
          onClose={() => setSelectedComplaintId(null)}
          onUpdated={(msg) => {
            toast(msg);
            loadAll();
          }}
          onError={(msg) => toast(msg)}
        />
      )}

      {selectedCall && (
        <CallDetailDrawer
          call={selectedCall}
          onClose={() => setSelectedCall(null)}
          onOpenComplaint={(id) => {
            setSelectedCall(null);
            setSelectedComplaintId(id);
          }}
        />
      )}

      {selectedCitizen && (
        <CitizenProfileModal
          citizen={selectedCitizen}
          complaints={complaints.filter((x) => x.citizen_id === selectedCitizen.id)}
          calls={calls.filter((x) => x.citizen_id === selectedCitizen.id)}
          onClose={() => setSelectedCitizen(null)}
          onOpenComplaint={(id) => {
            setSelectedCitizen(null);
            setSelectedComplaintId(id);
          }}
          onError={toast}
        />
      )}

      {modal === 'complaint' && (
        <ComplaintFormModal
          categories={categories}
          regions={regions}
          organizations={organizations}
          requirePassport={requirePassport}
          onClose={() => setModal(null)}
          onCreated={() => {
            setModal(null);
            toast('Murojaat ro‘yxatga olindi, tasniflandi va PDF yaratildi');
            loadAll();
          }}
          onError={toast}
        />
      )}

      {modal === 'citizen' && (
        <CreateCitizenModal
          regions={regions}
          onClose={() => setModal(null)}
          onSaved={() => {
            setModal(null);
            toast('Fuqaro bazaga qo‘shildi');
            loadAll();
          }}
          onError={toast}
        />
      )}

      {modal === 'ai-intake' && (
        <AICallIntakeModal
          onClose={() => setModal(null)}
          onDone={(res) => {
            toast(`AI qabul yakunlandi: ${String(res.complaint_number)} (${String(res.routing_status)})`);
            loadAll();
          }}
          onError={toast}
        />
      )}
    </>
  );
}

function ManagerDashboard({
  complaints,
  kpis,
  calls,
  period,
  setPeriod,
  onSelectComplaint,
  onSelectCall,
  onOpenIntake,
  toast,
}: {
  complaints: ComplaintItem[];
  kpis: ComplaintKpis;
  calls: CallItem[];
  period: string;
  setPeriod: (p: string) => void;
  onSelectComplaint: (id: string) => void;
  onSelectCall: (c: CallItem) => void;
  onOpenIntake: () => void;
  toast: (m: string) => void;
}) {
  const aiRatio = calls.length ? Math.round((calls.filter((c) => c.ai_handled).length / calls.length) * 100) : 0;
  const avgSec = calls.length ? Math.round(calls.reduce((acc, c) => acc + (c.duration_seconds || 0), 0) / calls.length) : 0;

  const cards: [string, string | number, React.ElementType, string][] = [
    ['Jami murojaatlar', kpis.total_complaints, Icon.ClipboardList, `Bugun: ${kpis.today_complaints}`],
    ['AI tasniflagan', kpis.ai_classified, Icon.Sparkles, `AI qamrovi: ${aiRatio}%`],
    ['Tashkilotga yo‘naltirilgan', kpis.routed_to_org, Icon.Building2, 'Yo‘naltirish dvigateli'],
    ['Rahbar tasdig‘ida', kpis.pending_approval, Icon.Clock, 'Kutilayotgan qaydlar'],
    ['Ko‘rib chiqilayotgan', kpis.in_progress, Icon.Loader, `O‘rtacha qo‘ng‘iroq: ${formatDuration(avgSec)}`],
    ['Hal etilgan murojaatlar', kpis.resolved, Icon.CircleCheck, 'Tasdiqlangan natijalar'],
  ];

  const byDateMap = new Map<string, { name: string; qo: number; mur: number }>();
  calls.forEach((c) => {
    const key = String(c.started_at || '').slice(5, 10) || 'Bugun';
    const cur = byDateMap.get(key) || { name: key, qo: 0, mur: 0 };
    cur.qo += 1;
    byDateMap.set(key, cur);
  });
  complaints.forEach((c) => {
    const key = String(c.created_at || '').slice(5, 10) || 'Bugun';
    const cur = byDateMap.get(key) || { name: key, qo: 0, mur: 0 };
    cur.mur += 1;
    byDateMap.set(key, cur);
  });
  const chartData = Array.from(byDateMap.values()).slice(-7);

  const catCounts = new Map<string, number>();
  complaints.forEach((c) => catCounts.set(c.category, (catCounts.get(c.category) || 0) + 1));
  const colors = ['#2563eb', '#06b6d4', '#8b5cf6', '#f59e0b', '#10b981'];
  const dist = Array.from(catCounts.entries()).map(([name, value], i) => ({
    name: name.split(',')[0],
    value,
    color: colors[i % colors.length],
  }));

  return (
    <section>
      <div className="filters">
        {['Bugun', '7 kun', '30 kun', 'Barcha davr'].map((x) => (
          <button className={period === x ? 'selected' : ''} onClick={() => setPeriod(x)} key={x}>
            {x}
          </button>
        ))}
      </div>

      <div className="period-title">
        <p>
          Operatsion ko‘rsatkichlar <span>• {period}</span>
        </p>
        <div className="row-gap">
          <button className="secondary" onClick={onOpenIntake}>
            <Icon.PhoneIncoming size={16} /> AI qo‘ng‘iroq qabuli sinovi
          </button>
          <button
            className="primary"
            onClick={() => {
              exportCSV('uzbridge-murojaatlar.csv', complaints);
              toast('Hisobot CSV formatida yuklandi');
            }}
          >
            <Icon.Download size={16} /> Hisobot yuklash
          </button>
        </div>
      </div>

      <div className="kpis">
        {cards.map(([label, value, I, sub]) => (
          <article className="kpi" key={label}>
            <div className="kpi-top">
              <span>{label}</span>
              <div className="soft">
                <I size={18} />
              </div>
            </div>
            <strong>{value}</strong>
            <small className="up">{sub}</small>
          </article>
        ))}
      </div>

      <div className="dashboard-grid">
        <Panel title="Qo‘ng‘iroqlar dinamikasi" sub="Kunlik qo‘ng‘iroqlar va murojaatlar oqimi">
          <ResponsiveContainer width="100%" height={245}>
            <LineChart data={chartData}>
              <XAxis dataKey="name" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="qo" stroke="#2563eb" strokeWidth={3} name="Qo‘ng‘iroqlar" />
              <Line type="monotone" dataKey="mur" stroke="#06b6d4" strokeWidth={3} name="Murojaatlar" />
            </LineChart>
          </ResponsiveContainer>
        </Panel>

        <Panel title="Murojaat kategoriyalari" sub="Rasmiy katalog bo‘yicha taqsimot">
          <ResponsiveContainer width="100%" height={245}>
            <PieChart>
              <Pie data={dist} dataKey="value" innerRadius={55} outerRadius={86} paddingAngle={3}>
                {dist.map((x) => (
                  <Cell key={x.name} fill={x.color} />
                ))}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
          <div className="legend">
            {dist.map((x) => (
              <span key={x.name}>
                <i style={{ background: x.color }} />
                {x.name} ({x.value})
              </span>
            ))}
          </div>
        </Panel>

        <Panel title="So‘nggi qo‘ng‘iroqlar" sub="AI va operator liniyalari">
          <div className="live">
            {calls.slice(0, 4).map((x) => (
              <button onClick={() => onSelectCall(x)} key={x.id}>
                <div className="pulse">
                  <Icon.Phone size={16} />
                </div>
                <div>
                  <b>{x.caller_name}</b>
                  <small>
                    {x.caller_phone} · {formatDuration(x.duration_seconds)}
                  </small>
                </div>
                <span>{x.status}</span>
              </button>
            ))}
          </div>
        </Panel>

        <Panel title="So‘nggi murojaatlar" sub="Yo‘naltirish va tasdiqlash holati">
          <div className="activity">
            {complaints.slice(0, 5).map((x) => (
              <div key={x.id} className="clickable-row" onClick={() => onSelectComplaint(x.id)}>
                <span>{x.complaint_number}</span>
                <b>{x.citizen_name}</b>
                <small>{x.primary_organization_name}</small>
                <div className="row-badges">
                  {badge(x.status)}
                  {x.latest_approval_status === 'PENDING_APPROVAL' && badge('PENDING_APPROVAL')}
                </div>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </section>
  );
}

function Panel({ title, sub, children }: { title: string; sub: string; children: React.ReactNode }) {
  return (
    <article className="panel">
      <div className="panel-head">
        <div>
          <h3>{title}</h3>
          <p>{sub}</p>
        </div>
      </div>
      {children}
    </article>
  );
}

function ComplaintsWorkspace({
  rows,
  total,
  totalPages,
  kpis,
  filters,
  setFilters,
  categories,
  regions,
  organizations,
  onSelect,
  onAdd,
  onOpenIntake,
  onReload,
  toast,
}: {
  rows: ComplaintItem[];
  total: number;
  totalPages: number;
  kpis: ComplaintKpis;
  filters: ComplaintQueryParams;
  setFilters: React.Dispatch<React.SetStateAction<ComplaintQueryParams>>;
  categories: CategoryItem[];
  regions: RegionItem[];
  organizations: OrganizationItem[];
  onSelect: (c: ComplaintItem) => void;
  onAdd: () => void;
  onOpenIntake: () => void;
  onReload: () => Promise<void>;
  toast: (m: string) => void;
}) {
  const [districts, setDistricts] = useState<DistrictItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkOrgId, setBulkOrgId] = useState('');
  const [showColMenu, setShowColMenu] = useState(false);
  const [hiddenCols, setHiddenCols] = useState<string[]>([]);

  useEffect(() => {
    if (!filters.region_id || filters.region_id === 'ALL') {
      setDistricts([]);
      return;
    }
    api.listDistricts(filters.region_id).then(setDistricts).catch(() => setDistricts([]));
  }, [filters.region_id]);

  const subcategories = useMemo(() => {
    const cat = categories.find((c) => c.id === filters.category_id);
    return cat ? cat.subcategories : [];
  }, [categories, filters.category_id]);

  const toggleCol = (col: string) =>
    setHiddenCols((prev) => (prev.includes(col) ? prev.filter((x) => x !== col) : [...prev, col]));

  const toggleSelectAll = () => {
    if (selectedIds.length === rows.length) setSelectedIds([]);
    else setSelectedIds(rows.map((r) => r.id));
  };

  const presetKey = 'uzbridge_complaint_filter_preset';
  const savePreset = () => {
    localStorage.setItem(presetKey, JSON.stringify(filters));
    toast('Filtr to‘plami saqlandi');
  };
  const loadPreset = () => {
    try {
      const raw = localStorage.getItem(presetKey);
      if (raw) {
        setFilters({ ...DEFAULT_FILTER, ...JSON.parse(raw), page: 1 });
        toast('Saqlangan filtr qo‘llanildi');
      } else {
        toast('Saqlangan filtr topilmadi');
      }
    } catch {
      toast('Filtrni o‘qib bo‘lmadi');
    }
  };

  const kpiCards: [string, number][] = [
    ['Jami murojaatlar', kpis.total_complaints],
    ['Bugun kelib tushgan', kpis.today_complaints],
    ['Yangi murojaatlar', kpis.new_complaints],
    ['AI tasniflagan', kpis.ai_classified],
    ["Tashkilotga yo'naltirilgan", kpis.routed_to_org],
    ["Rahbar tasdig'ida", kpis.pending_approval],
    ["Ko'rib chiqilayotgan", kpis.in_progress],
    ['Hal etilgan', kpis.resolved],
  ];

  const colVisible = (key: string) => !hiddenCols.includes(key);

  return (
    <section>
      <div className="kpis-8">
        {kpiCards.map(([label, val]) => (
          <article className="kpi compact-kpi" key={label}>
            <span>{label}</span>
            <strong>{val}</strong>
          </article>
        ))}
      </div>

      <section className="panel filter-panel">
        <div className="row-between" style={{ marginBottom: 10 }}>
          <h3>Kengaytirilgan qidiruv va filtrlar</h3>
          <div className="row-gap">
            <button type="button" className="secondary" onClick={savePreset}>
              <Icon.Bookmark size={14} /> Filtrni saqlash
            </button>
            <button type="button" className="secondary" onClick={loadPreset}>
              Saqlangan filtr
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => setFilters(DEFAULT_FILTER)}
            >
              <Icon.RotateCcw size={14} /> Tozalash
            </button>
          </div>
        </div>

        <div className="filter-grid">
          <select
            className="inline-select"
            value={filters.date_preset || ''}
            onChange={(e) => setFilters((f) => ({ ...f, date_preset: e.target.value, page: 1 }))}
          >
            <option value="">Sana: Barcha davr</option>
            <option value="today">Bugun</option>
            <option value="yesterday">Kecha</option>
            <option value="7d">Oxirgi 7 kun</option>
            <option value="30d">Oxirgi 30 kun</option>
            <option value="custom">Maxsus oraliq</option>
          </select>

          <select
            className="inline-select"
            value={filters.region_id || 'ALL'}
            onChange={(e) => setFilters((f) => ({ ...f, region_id: e.target.value, district_id: 'ALL', page: 1 }))}
          >
            <option value="ALL">Hudud: Barcha viloyatlar</option>
            {regions.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name_uz}
              </option>
            ))}
          </select>

          <select
            className="inline-select"
            disabled={!filters.region_id || filters.region_id === 'ALL'}
            value={filters.district_id || 'ALL'}
            onChange={(e) => setFilters((f) => ({ ...f, district_id: e.target.value, page: 1 }))}
          >
            <option value="ALL">Tuman/Shahar: Barchasi</option>
            {districts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name_uz}
              </option>
            ))}
          </select>

          <select
            className="inline-select"
            value={filters.category_id || 'ALL'}
            onChange={(e) => setFilters((f) => ({ ...f, category_id: e.target.value, subcategory_id: 'ALL', page: 1 }))}
          >
            <option value="ALL">Kategoriya: Barchasi</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name_uz}
              </option>
            ))}
          </select>

          <select
            className="inline-select"
            disabled={!filters.category_id || filters.category_id === 'ALL'}
            value={filters.subcategory_id || 'ALL'}
            onChange={(e) => setFilters((f) => ({ ...f, subcategory_id: e.target.value, page: 1 }))}
          >
            <option value="ALL">Subkategoriya: Barchasi</option>
            {subcategories.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name_uz}
              </option>
            ))}
          </select>

          <select
            className="inline-select"
            value={filters.organization_id || 'ALL'}
            onChange={(e) => setFilters((f) => ({ ...f, organization_id: e.target.value, page: 1 }))}
          >
            <option value="ALL">Tashkilot: Barchasi</option>
            {organizations.map((o) => (
              <option key={o.id} value={o.id}>
                {o.short_name}
              </option>
            ))}
          </select>

          <select
            className="inline-select"
            value={filters.status || 'ALL'}
            onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value, page: 1 }))}
          >
            <option value="ALL">Murojaat holati: Barchasi</option>
            {COMPLAINT_STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select
            className="inline-select"
            value={filters.priority || 'ALL'}
            onChange={(e) => setFilters((f) => ({ ...f, priority: e.target.value, page: 1 }))}
          >
            <option value="ALL">Ustuvorlik: Barchasi</option>
            {PRIORITY_OPTIONS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>

          <select
            className="inline-select"
            value={filters.assignment_status || 'ALL'}
            onChange={(e) => setFilters((f) => ({ ...f, assignment_status: e.target.value, page: 1 }))}
          >
            <option value="ALL">Taqsimlash: Barchasi</option>
            <option value="UNASSIGNED">Taqsimlanmagan</option>
            <option value="AI_RECOMMENDED">Avtomatik tavsiya qilindi</option>
            <option value="ASSIGNED">Biriktirildi</option>
            <option value="MANUALLY_CHANGED">Qo‘lda o‘zgartirildi</option>
          </select>

          <select
            className="inline-select"
            value={filters.approval_status || 'ALL'}
            onChange={(e) => setFilters((f) => ({ ...f, approval_status: e.target.value, page: 1 }))}
          >
            <option value="ALL">Tasdiqlash: Barchasi</option>
            <option value="PENDING_APPROVAL">Kutilmoqda (Rahbar tasdig‘ida)</option>
            <option value="APPROVED">Tasdiqlandi</option>
            <option value="REJECTED">Rad etildi</option>
            <option value="RETURNED">Qaytarildi</option>
          </select>

          <input
            className="inline-input"
            placeholder="ID, F.I.Sh., telefon, tashkilot, matn..."
            value={filters.q || ''}
            onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value, page: 1 }))}
          />
        </div>

        {filters.date_preset === 'custom' && (
          <div className="row-gap" style={{ marginTop: 10 }}>
            <input
              type="date"
              className="inline-input"
              value={filters.date_from || ''}
              onChange={(e) => setFilters((f) => ({ ...f, date_from: e.target.value, page: 1 }))}
            />
            <input
              type="date"
              className="inline-input"
              value={filters.date_to || ''}
              onChange={(e) => setFilters((f) => ({ ...f, date_to: e.target.value, page: 1 }))}
            />
          </div>
        )}
      </section>

      <section className="table-wrap" style={{ marginTop: 14 }}>
        <div className="page-head">
          <div>
            <h2>Murojaatlar reyestri</h2>
            <p>Natijalar soni: {total} ta murojaat (server-side filtr va sahifalash)</p>
          </div>
          <div className="row-gap">
            <button className="secondary" onClick={onOpenIntake}>
              <Icon.PhoneIncoming size={15} /> AI qo‘ng‘iroq qabuli
            </button>
            <button
              className="secondary"
              onClick={() => {
                exportCSV('murojaatlar-filtr.csv', rows);
                toast('Filtrlangan ro‘yxat CSV ga eksport qilindi');
              }}
            >
              <Icon.Download size={15} /> CSV eksport
            </button>
            <button className="primary" onClick={onAdd}>
              <Icon.Plus size={16} /> Murojaat qo‘shish
            </button>
          </div>
        </div>

        <div className="table-tools wrap-tools">
          <button
            onClick={() =>
              setFilters((f) => ({ ...f, sort_dir: f.sort_dir === 'desc' ? 'asc' : 'desc', page: 1 }))
            }
          >
            <Icon.ArrowUpDown size={15} /> {filters.sort_dir === 'desc' ? 'Eng yangilari' : 'Eng eskilari'}
          </button>
          <div style={{ position: 'relative' }}>
            <button onClick={() => setShowColMenu((v) => !v)}>
              <Icon.Columns3 size={15} /> Ustunlar
            </button>
            {showColMenu && (
              <div className="col-menu">
                {[
                  ['region', 'Viloyat'],
                  ['district', 'Tuman'],
                  ['category', 'Kategoriya'],
                  ['subcategory', 'Subkategoriya'],
                  ['org', 'Tashkilot'],
                ].map(([k, lbl]) => (
                  <label key={k}>
                    <input type="checkbox" checked={colVisible(k)} onChange={() => toggleCol(k)} /> {lbl}
                  </label>
                ))}
              </div>
            )}
          </div>

          {selectedIds.length > 0 && (
            <div className="row-gap">
              <span className="badge yangi">{selectedIds.length} ta tanlandi</span>
              <button
                className="secondary"
                onClick={async () => {
                  const res = await api.bulkComplaints(selectedIds, 'generate_pdf');
                  toast(`${res.processed} ta PDF yaratildi`);
                  setSelectedIds([]);
                  onReload();
                }}
              >
                Ommaviy PDF yaratish
              </button>
              <select className="inline-select" value={bulkOrgId} onChange={(e) => setBulkOrgId(e.target.value)}>
                <option value="">Tashkilot tanlash...</option>
                {organizations.filter((o) => o.is_active).map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.short_name}
                  </option>
                ))}
              </select>
              {bulkOrgId && (
                <button
                  className="primary"
                  onClick={async () => {
                    const res = await api.bulkComplaints(selectedIds, 'assign_organization', bulkOrgId);
                    toast(`${res.processed} ta murojaat biriktirildi`);
                    setSelectedIds([]);
                    onReload();
                  }}
                >
                  Biriktirish
                </button>
              )}
            </div>
          )}

          <span>
            Sahifa {filters.page || 1} / {totalPages}
          </span>
        </div>

        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th onClick={(e) => e.stopPropagation()}>
                  <input
                    type="checkbox"
                    checked={rows.length > 0 && selectedIds.length === rows.length}
                    onChange={toggleSelectAll}
                  />{' '}
                  №
                </th>
                <th>Murojaat ID</th>
                <th>Fuqaro F.I.Sh.</th>
                <th>Telefon / Pasport</th>
                {colVisible('region') && <th>Viloyat</th>}
                {colVisible('district') && <th>Tuman</th>}
                {colVisible('category') && <th>Kategoriya</th>}
                {colVisible('subcategory') && <th>Subkategoriya</th>}
                {colVisible('org') && <th>Tashkilot</th>}
                <th>Ustuvorlik</th>
                <th>Holat</th>
                <th>PDF</th>
                <th>Kelib tushgan sana</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={14} className="empty-state">
                    Filtr shartlariga mos murojaatlar topilmadi.
                  </td>
                </tr>
              ) : (
                rows.map((x, idx) => (
                  <tr onClick={() => onSelect(x)} key={x.id}>
                    <td onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(x.id)}
                        onChange={() =>
                          setSelectedIds((prev) =>
                            prev.includes(x.id) ? prev.filter((i) => i !== x.id) : [...prev, x.id]
                          )
                        }
                      />{' '}
                      {((filters.page || 1) - 1) * (filters.page_size || 12) + idx + 1}
                    </td>
                    <td>
                      <b>{x.complaint_number}</b>
                      {x.is_draft && <small className="badge kutilmoqda">Qoralama</small>}
                    </td>
                    <td>
                      {x.citizen_name}
                      <small>{x.title}</small>
                    </td>
                    <td>
                      {x.citizen_phone}
                      <small>ID: {displayValue(x.citizen_passport_masked)}</small>
                    </td>
                    {colVisible('region') && <td>{x.citizen_region || '—'}</td>}
                    {colVisible('district') && <td>{x.citizen_district || '—'}</td>}
                    {colVisible('category') && <td>{x.category}</td>}
                    {colVisible('subcategory') && <td>{x.subcategory || '—'}</td>}
                    {colVisible('org') && <td>{x.primary_organization_name}</td>}
                    <td>{badge(x.priority)}</td>
                    <td>
                      <div className="row-badges">
                        {badge(x.status)}
                        {x.latest_approval_status === 'PENDING_APPROVAL' && badge('PENDING_APPROVAL')}
                      </div>
                    </td>
                    <td>
                      <PdfButton complaintId={x.id} onError={toast} />
                    </td>
                    <td>{formatDateTime(x.created_at)}</td>
                    <td onClick={(e) => e.stopPropagation()}>
                      <button className="secondary" onClick={() => onSelect(x)}>
                        Ko‘rish
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <footer className="pagination">
          <span>
            Jami: {total} ta · Sahifa {filters.page || 1} / {totalPages}
          </span>
          <div>
            <button
              disabled={(filters.page || 1) <= 1}
              onClick={() => setFilters((f) => ({ ...f, page: Math.max(1, (f.page || 1) - 1) }))}
            >
              ‹
            </button>
            <button className="selected">{filters.page || 1}</button>
            <button
              disabled={(filters.page || 1) >= totalPages}
              onClick={() => setFilters((f) => ({ ...f, page: Math.min(totalPages, (f.page || 1) + 1) }))}
            >
              ›
            </button>
          </div>
        </footer>
      </section>
    </section>
  );
}

function CallsSection({
  rows,
  onSelect,
  onOpenIntake,
  toast,
}: {
  rows: CallItem[];
  onSelect: (c: CallItem) => void;
  onOpenIntake: () => void;
  toast: (m: string) => void;
}) {
  return (
    <section className="table-wrap">
      <div className="page-head">
        <div>
          <h2>Qo‘ng‘iroqlar tarixi</h2>
          <p>{rows.length} ta qo‘ng‘iroq</p>
        </div>
        <div className="row-gap">
          <button className="primary" onClick={onOpenIntake}>
            <Icon.PhoneIncoming size={16} /> AI qo‘ng‘iroq qabulini sinash
          </button>
          <button
            className="secondary"
            onClick={() => {
              exportCSV('uzbridge-qongiroqlar.csv', rows);
              toast('Qo‘ng‘iroqlar CSV fayli yuklandi');
            }}
          >
            <Icon.Download size={16} /> CSV yuklash
          </button>
        </div>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Qo‘ng‘iroq ID</th>
              <th>Fuqaro / Telefon</th>
              <th>Boshlangan vaqt</th>
              <th>Davomiyligi</th>
              <th>AI / Operator</th>
              <th>Holat</th>
              <th>Murojaat</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((x) => (
              <tr key={x.id} onClick={() => onSelect(x)}>
                <td>
                  <b>{x.id.slice(0, 8).toUpperCase()}</b>
                </td>
                <td>
                  {x.caller_name}
                  <small>{x.caller_phone}</small>
                </td>
                <td>{formatDateTime(x.started_at)}</td>
                <td>{formatDuration(x.duration_seconds)}</td>
                <td>{x.transferred_to_operator ? 'Operatorga uzatilgan' : 'AI hal qilgan'}</td>
                <td>{badge(x.status)}</td>
                <td>{x.complaint_number || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function ManagerApprovalsSection({
  rows,
  onOpenComplaint,
  onCancel,
}: {
  rows: ApprovalRequestItem[];
  onOpenComplaint: (complaintId: string) => void;
  onCancel: (requestId: string) => void;
}) {
  const [filter, setFilter] = useState<'ALL' | 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'RETURNED'>('ALL');
  const shown = filter === 'ALL' ? rows : rows.filter((r) => r.approval_status === filter);

  return (
    <section className="table-wrap">
      <div className="page-head">
        <div>
          <h2>Yuborilgan tasdiqlash so‘rovlari</h2>
          <p>Direktor ko‘rib chiqishi uchun yuborilgan barcha holat o‘zgarishlari va tayyorlangan murojaatlar</p>
        </div>
        <div className="row-gap">
          {(['ALL', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'RETURNED'] as const).map((st) => (
            <button key={st} className={filter === st ? 'primary' : 'secondary'} onClick={() => setFilter(st)}>
              {st === 'ALL' ? 'Barchasi' : approvalBadgeLabel(st)}
            </button>
          ))}
        </div>
      </div>

      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Murojaat</th>
              <th>Fuqaro</th>
              <th>Avvalgi holat</th>
              <th>Taklif etilgan holat</th>
              <th>Menejer qaydi</th>
              <th>Tasdiqlash holati</th>
              <th>Direktor izohi</th>
              <th>Amallar</th>
            </tr>
          </thead>
          <tbody>
            {shown.length === 0 ? (
              <tr>
                <td colSpan={8} className="empty-state">
                  Tanlangan filtr bo‘yicha so‘rovlar topilmadi.
                </td>
              </tr>
            ) : (
              shown.map((r) => (
                <tr key={r.id} onClick={() => onOpenComplaint(r.complaint_id)}>
                  <td>
                    <b>{r.complaint_number}</b>
                    <small>{formatDateTime(r.created_at)}</small>
                  </td>
                  <td>{r.citizen_name}</td>
                  <td>{badge(r.current_status)}</td>
                  <td>{badge(r.proposed_status)}</td>
                  <td className="note-cell">{r.manager_note}</td>
                  <td>{badge(r.approval_status)}</td>
                  <td className="note-cell">{r.rejection_reason || '—'}</td>
                  <td>
                    <div className="row-gap" onClick={(e) => e.stopPropagation()}>
                      <button className="secondary" onClick={() => onOpenComplaint(r.complaint_id)}>
                        Ochish
                      </button>
                      {r.approval_status === 'PENDING_APPROVAL' && (
                        <button className="secondary" onClick={() => onCancel(r.id)}>
                          Bekor qilish
                        </button>
                      )}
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

function CitizensSection({
  rows,
  onAdd,
  onViewProfile,
}: {
  rows: CitizenItem[];
  onAdd: () => void;
  onViewProfile: (c: CitizenItem) => void;
}) {
  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Fuqarolar bazasi</h2>
          <p>{rows.length} ta fuqaro profili (pasport raqamlari shifrlangan va niqoblangan)</p>
        </div>
        <button className="primary" onClick={onAdd}>
          <Icon.UserPlus size={16} /> Fuqaro qo‘shish
        </button>
      </div>
      <div className="citizens">
        {rows.map((x) => (
          <article key={x.id}>
            <div className="avatar big">
              {x.full_name
                .split(' ')
                .map((z) => z[0])
                .join('')
                .slice(0, 2)}
            </div>
            <h3>{x.full_name}</h3>
            <p>{x.phone}</p>
            <p className="muted">
              {x.region} {x.district ? `· ${x.district}` : ''}
            </p>
            <p className="muted">Pasport: {displayValue(x.passport_masked)}</p>
            <div>
              <span>
                {x.complaints_count}
                <small>Murojaatlar</small>
              </span>
              <span>
                {x.calls_count}
                <small>Qo‘ng‘iroqlar</small>
              </span>
              <span>
                {x.resolved_count}
                <small>Hal etilgan</small>
              </span>
            </div>
            <button className="secondary" onClick={() => onViewProfile(x)}>
              Profilni ko‘rish
            </button>
          </article>
        ))}
      </div>
    </section>
  );
}

function ManagerAIView({
  complaints,
  categories,
  onSelect,
  onOpenIntake,
}: {
  complaints: ComplaintItem[];
  categories: CategoryItem[];
  onSelect: (id: string) => void;
  onOpenIntake: () => void;
}) {
  const sentiment = ['Ijobiy', 'Neytral', 'Salbiy'].map((name, i) => ({
    name,
    value: complaints.filter((x) => x.sentiment === name).length,
    color: ['#10b981', '#64748b', '#ef4444'][i],
  }));

  return (
    <section>
      <div className="ai-banner">
        <div>
          <span>
            <Icon.Sparkles size={16} /> IKKI BOSQICHLI AI TASNIFLASH VA YO‘NALTIRISH
          </span>
          <h2>AI tahlili va tavsiyalar</h2>
          <p>
            Stage 1: AI fuqaro ma’lumotlari va murojaatni ajratib oladi. Stage 2: Backend rasmiy {categories.length} ta
            kategoriya va hududiy jadvallar bilan tekshiradi.
          </p>
        </div>
        <button className="secondary" onClick={onOpenIntake}>
          <Icon.PhoneIncoming size={16} /> AI qabulni sinash
        </button>
      </div>
      <div className="kpis">
        <article className="kpi">
          <span>AI tasniflagan murojaatlar</span>
          <strong>{complaints.filter((c) => c.classification_status === 'AI_CLASSIFIED').length}</strong>
          <small>Yuqori ishonch darajasi</small>
        </article>
        <article className="kpi">
          <span>Qo‘lda tekshirish kerak</span>
          <strong>{complaints.filter((c) => c.classification_status === 'NEEDS_MANUAL_CLASSIFICATION').length}</strong>
          <small>Past ishonch chegarasi</small>
        </article>
        <article className="kpi">
          <span>Shoshilinch / Yuqori ustuvorlik</span>
          <strong>{complaints.filter((c) => ['Yuqori', 'Shoshilinch'].includes(c.priority)).length}</strong>
          <small>Tezkor ko‘rib chiqish</small>
        </article>
      </div>
      <div className="dashboard-grid">
        <Panel title="Kayfiyat tahlili" sub="Murojaat matnidagi umumiy kayfiyat">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={sentiment}>
              <XAxis dataKey="name" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="value">
                {sentiment.map((x) => (
                  <Cell key={x.name} fill={x.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Panel>
        <Panel title="AI tavsiyalari" sub="Aniqlangan ustuvor yo‘nalishlar">
          <div className="insights">
            <p>
              <Icon.TrendingUp /> Har bir murojaat ikki bosqichli tekshiruvdan so‘ng tashkilotlarga yo‘naltiriladi.
            </p>
            <p>
              <Icon.Building2 /> Tashkilot biriktirilmagan murojaatlar menejer tomonidan qo‘lda yo‘naltiriladi.
            </p>
            <p>
              <Icon.Lock /> Shaxsiy pasport ma’lumotlari tashqi AI modellariga yuborilmaydi.
            </p>
          </div>
        </Panel>
      </div>
      <div className="analysis-list">
        <h3>So‘nggi AI tahlillari</h3>
        {complaints.slice(0, 6).map((x) => (
          <article key={x.id} className="clickable-row" onClick={() => onSelect(x.id)}>
            <div>
              <b>
                {x.complaint_number} · {x.citizen_name}
              </b>
              <p>{x.ai_summary || x.description}</p>
            </div>
            {badge(x.category)}
            {badge(x.sentiment)}
            <strong>{x.priority}</strong>
          </article>
        ))}
      </div>
    </section>
  );
}

function ManagerOperatorMonitor({
  operatorInfo,
  calls,
  kpis,
  onSimulateCall,
}: {
  operatorInfo: { name: string; extension: string; status: string; waiting_count: number; max_operator_seats: number; telephony_mode: string } | null;
  calls: CallItem[];
  kpis: ComplaintKpis;
  onSimulateCall: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);

  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Operator monitoringi</h2>
          <p>Yagona faol operator o‘rni (MAX_OPERATOR_SEATS={operatorInfo?.max_operator_seats || 1})</p>
        </div>
        <button
          className="primary"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await onSimulateCall();
            } finally {
              setBusy(false);
            }
          }}
        >
          <Icon.PhoneIncoming size={16} /> {busy ? 'Yuborilmoqda...' : 'Demo AI qo‘ng‘iroq + handoff sinovi'}
        </button>
      </div>

      <div className="operators">
        <article>
          <div className="avatar big">UO</div>
          <div>
            <h3>{operatorInfo?.name || 'UzBridge operatori'}</h3>
            <p>
              SIP: {operatorInfo?.extension || '1001'} · Rejim: {operatorInfo?.telephony_mode === 'asterisk' ? 'Asterisk ARI' : 'Demo telefoniya'}
            </p>
          </div>
          {badge(operatorInfo?.status || 'ONLINE')}
          <hr />
          <div className="stat">
            <span>
              {calls.length}
              <small>Jami qo‘ng‘iroqlar</small>
            </span>
            <span>
              {operatorInfo?.waiting_count || 0}
              <small>Navbatdagi qo‘ng‘iroqlar</small>
            </span>
            <span>
              {kpis.resolved}
              <small>Hal etilgan</small>
            </span>
          </div>
          <small className="muted">
            Operator holati va qo‘ng‘iroq boshqaruvi faqat Operator rolidagi foydalanuvchi tomonidan bajariladi.
          </small>
        </article>
      </div>
    </section>
  );
}

function LegalDatabaseView({ query, categories }: { query: string; categories: CategoryItem[] }) {
  const [cat, setCat] = useState('ALL');
  const shown = LEGAL_ARTICLES.filter(
    (a) =>
      (cat === 'ALL' || a.category === cat) &&
      `${a.code} ${a.title} ${a.summary}`.toLowerCase().includes(query.toLowerCase())
  );
  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Qonunchilik bazasi</h2>
          <p>O‘zbekiston Respublikasi “Iste’molchilarning huquqlarini himoya qilish to‘g‘risida”gi Qonuni</p>
        </div>
        <select className="inline-select" value={cat} onChange={(e) => setCat(e.target.value)}>
          <option value="ALL">Barcha sohalar</option>
          {categories.map((c) => (
            <option key={c.id} value={c.name_uz}>
              {c.name_uz}
            </option>
          ))}
        </select>
      </div>
      <div className="citizens">
        {shown.map((a) => (
          <article key={a.code}>
            {badge(a.category)}
            <h3>
              {a.code}: {a.title}
            </h3>
            <p>{a.summary}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

function OrganizationsDirectoryView({ organizations, query }: { organizations: OrganizationItem[]; query: string }) {
  const shown = organizations.filter((o) =>
    `${o.official_name} ${o.short_name} ${o.org_type} ${o.region_name}`.toLowerCase().includes(query.toLowerCase())
  );
  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Mas’ul tashkilotlar katalogi</h2>
          <p>{shown.length} ta tashkilot (Demo tashkilotlar alohida [DEMO] belgisi bilan ko‘rsatilgan)</p>
        </div>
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
                <span className={`badge ${o.is_active ? 'online' : 'offline'}`}>{o.is_active ? 'Faol' : 'Faol emas'}</span>
              </div>
            </div>
            <h3>{o.official_name}</h3>
            <p>
              {o.org_type} · {o.region_name} {o.district_name ? `/ ${o.district_name}` : ''}
            </p>
            <p className="muted">
              Bo‘lim: {o.responsible_department || '—'} · Tel: {o.phone || '—'}
            </p>
            <p className="muted">Manzil: {o.address || '—'}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

function ManagerReportsView({
  complaints,
  calls,
  kpis,
  toast,
}: {
  complaints: ComplaintItem[];
  calls: CallItem[];
  kpis: ComplaintKpis;
  toast: (m: string) => void;
}) {
  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Tahliliy hisobotlar</h2>
          <p>PostgreSQL ma’lumotlari asosida shakllantirilgan eksportlar</p>
        </div>
        <button
          className="primary"
          onClick={() => {
            exportCSV('uzbridge-hisobot.csv', complaints);
            toast('To‘liq CSV hisobot yuklab olindi');
          }}
        >
          <Icon.Download size={16} /> CSV eksport
        </button>
      </div>
      <div className="reports">
        {[
          ['Qo‘ng‘iroqlar reestri', 'Barcha kiruvchi aloqa yozuvlari', calls.length, () => exportCSV('qongiroqlar.csv', calls)],
          ['Jami murojaatlar', 'Kategoriyalar va tashkilotlar kesimida', kpis.total_complaints, () => exportCSV('murojaatlar.csv', complaints)],
          ['Hal etilgan murojaatlar', 'Direktor tasdiqlagan yechimlar', kpis.resolved, () => exportCSV('hal-etilgan.csv', complaints.filter((x) => x.status === 'Hal etildi'))],
          ['Tasdiqlash kutilmoqda', 'Rahbar ko‘rib chiqishidagi murojaatlar', kpis.pending_approval, () => exportCSV('tasdiqlash-kutilmoqda.csv', complaints.filter((x) => x.latest_approval_status === 'PENDING_APPROVAL'))],
        ].map(([t, s, n, fn]) => (
          <article key={String(t)}>
            <div className="soft">
              <Icon.FileBarChart size={21} />
            </div>
            <h3>{String(t)}</h3>
            <p>{String(s)}</p>
            <strong>{String(n)}</strong>
            <button
              className="secondary"
              onClick={() => {
                (fn as () => void)();
                toast(`${String(t)} eksport qilindi`);
              }}
            >
              Hisobotni yuklash <Icon.ArrowUpRight size={15} />
            </button>
          </article>
        ))}
      </div>
    </section>
  );
}

function ManagerSettingsView({
  dark,
  setDark,
  policies,
  toast,
}: {
  dark: boolean;
  setDark: (x: boolean) => void;
  policies: SystemPolicyItem[];
  toast: (x: string) => void;
}) {
  return (
    <section className="settings">
      <div className="page-head">
        <div>
          <h2>Tizim sozlamalari</h2>
          <p>Interfeys va shaxsiy ma’lumotlar siyosati</p>
        </div>
      </div>
      {policies.map((p) => (
        <article key={p.key}>
          <div className="soft">
            <Icon.ShieldCheck size={20} />
          </div>
          <div>
            <h3>{p.key}</h3>
            <p>{p.description}</p>
          </div>
          <span className="badge online">{p.value}</span>
        </article>
      ))}
      <article>
        <div className="soft">
          <Icon.Moon size={20} />
        </div>
        <div>
          <h3>Tungi rejim</h3>
          <p>Interfeys mavzusini o‘zgartirish</p>
        </div>
        <button className={dark ? 'switch on' : 'switch'} onClick={() => setDark(!dark)}>
          <i />
        </button>
      </article>
      <article>
        <div className="soft">
          <Icon.RefreshCw size={20} />
        </div>
        <div>
          <h3>API diagnostikasi</h3>
          <p>Backend xizmati holatini tekshirish</p>
        </div>
        <button
          className="secondary"
          onClick={async () => {
            try {
              const h = await api.health();
              toast(`API: ${h.status} · DB: ${h.database} · AI: ${h.ai_provider || 'demo'}`);
            } catch (e) {
              toast(e instanceof Error ? e.message : 'Xatolik');
            }
          }}
        >
          Tekshirish
        </button>
      </article>
    </section>
  );
}

function ComplaintReviewDrawer({
  complaintId,
  categories,
  regions,
  organizations,
  onClose,
  onUpdated,
  onError,
}: {
  complaintId: string;
  categories: CategoryItem[];
  regions: RegionItem[];
  organizations: OrganizationItem[];
  onClose: () => void;
  onUpdated: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [detail, setDetail] = useState<ComplaintDetail | null>(null);
  const [districts, setDistricts] = useState<DistrictItem[]>([]);
  const [mahallas, setMahallas] = useState<MahallaItem[]>([]);
  const [fullPassport, setFullPassport] = useState<string | null>(null);

  // Editable review state
  const [categoryId, setCategoryId] = useState('');
  const [subcategoryId, setSubcategoryId] = useState('');
  const [regionId, setRegionId] = useState('');
  const [districtId, setDistrictId] = useState('');
  const [mahallaId, setMahallaId] = useState('');
  const [primaryOrgId, setPrimaryOrgId] = useState('');
  const [secondaryOrgIds, setSecondaryOrgIds] = useState<string[]>([]);
  const [priority, setPriority] = useState('O‘rta');
  const [managerEditedText, setManagerEditedText] = useState('');
  const [managerFormalText, setManagerFormalText] = useState('');
  const [proposedStatus, setProposedStatus] = useState<string>("Rahbar tasdig'ida");
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const data = await api.getComplaint(complaintId);
      setDetail(data);
      setCategoryId(data.category_id || '');
      setSubcategoryId(data.subcategory_id || '');
      setRegionId(data.region_id || '');
      setDistrictId(data.district_id || '');
      setMahallaId(data.mahalla_id || '');
      setPrimaryOrgId(data.primary_organization_id || '');
      setSecondaryOrgIds(data.secondary_organizations.map((s) => s.id));
      setPriority(data.priority || 'O‘rta');
      setManagerEditedText(data.manager_edited_text || '');
      setManagerFormalText(data.manager_formal_text || '');
      setProposedStatus(data.status === 'Yangi' ? 'Tashkilotga yuborildi' : data.status);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Murojaat tafsilotlarini yuklab bo‘lmadi');
    }
  };

  useEffect(() => {
    load();
    setFullPassport(null);
  }, [complaintId]);

  useEffect(() => {
    if (!regionId) {
      setDistricts([]);
      return;
    }
    api.listDistricts(regionId).then(setDistricts).catch(() => setDistricts([]));
  }, [regionId]);

  useEffect(() => {
    if (!districtId) {
      setMahallas([]);
      return;
    }
    api.listMahallas(districtId).then(setMahallas).catch(() => setMahallas([]));
  }, [districtId]);

  const subcategories = useMemo(() => {
    const cat = categories.find((c) => c.id === categoryId);
    return cat ? cat.subcategories : [];
  }, [categories, categoryId]);

  const pendingReq = detail?.approval_requests.find((r) => r.approval_status === 'PENDING_APPROVAL');

  const saveReview = async () => {
    setBusy(true);
    try {
      await api.managerReviewComplaint(complaintId, {
        category_id: categoryId || null,
        subcategory_id: subcategoryId || null,
        region_id: regionId || null,
        district_id: districtId || null,
        mahalla_id: mahallaId || null,
        primary_organization_id: primaryOrgId || null,
        secondary_organization_ids: secondaryOrgIds,
        priority,
        manager_edited_text: managerEditedText,
        manager_formal_text: managerFormalText,
        internal_note: note.trim() || null,
        regenerate_pdf: true,
      });
      await load();
      onUpdated('Menejer tahrirlari va yangi PDF versiyasi saqlandi');
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Saqlashda xatolik');
    } finally {
      setBusy(false);
    }
  };

  const submitToDirector = async () => {
    if (note.trim().length < 3) {
      onError('Iltimos, kamida 3 ta belgidan iborat qayd/izoh kiriting');
      return;
    }
    setBusy(true);
    try {
      if (primaryOrgId) {
        await api.managerSubmitApproval(complaintId, {
          category_id: categoryId || null,
          subcategory_id: subcategoryId || null,
          region_id: regionId || null,
          district_id: districtId || null,
          mahalla_id: mahallaId || null,
          primary_organization_id: primaryOrgId,
          secondary_organization_ids: secondaryOrgIds,
          priority,
          manager_edited_text: managerEditedText,
          manager_formal_text: managerFormalText,
          proposed_status: proposedStatus,
          manager_note: note.trim(),
        });
      } else {
        await api.submitApprovalRequest(complaintId, proposedStatus, note.trim());
      }
      setNote('');
      await load();
      onUpdated('Qayd rahbarga tasdiqlash uchun yuborildi.');
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Yuborishda xatolik');
    } finally {
      setBusy(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      await api.uploadAttachment(complaintId, file);
      await load();
      onUpdated(`${file.name} muvaffaqiyatli yuklandi`);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Fayl yuklashda xatolik');
    } finally {
      setBusy(false);
      e.target.value = '';
    }
  };

  return (
    <div className="overlay" onMouseDown={onClose}>
      <aside className="detail wide-detail" onMouseDown={(e) => e.stopPropagation()}>
        <div className="detail-head">
          <div>
            <span>MUROJAATNI KO‘RIB CHIQISH VA YO‘NALTIRISH</span>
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
              <div style={{ flex: 1 }}>
                <h3>{detail.citizen_name}</h3>
                <p>
                  {detail.citizen_phone} · {detail.citizen_region} {detail.citizen_district}{' '}
                  {detail.citizen?.mahalla ? `· ${detail.citizen.mahalla}` : ''}
                </p>
                <div className="row-gap" style={{ marginTop: 4 }}>
                  <small>
                    Pasport: <b>{fullPassport || displayValue(detail.citizen?.passport_masked)}</b>
                  </small>
                  {detail.citizen?.has_passport && !fullPassport && (
                    <button
                      type="button"
                      className="secondary"
                      style={{ padding: '2px 8px', fontSize: 11 }}
                      onClick={async () => {
                        try {
                          const res = await api.getCitizenPassport(detail.citizen!.id);
                          setFullPassport(res.passport_number);
                        } catch (err) {
                          onError(err instanceof Error ? err.message : 'Ruxsat yo‘q');
                        }
                      }}
                    >
                      Pasportni ko‘rish (audit)
                    </button>
                  )}
                </div>
              </div>
            </div>

            <IdentityFields citizen={detail.citizen} />
            {detail.returned_reason && (
              <div className="rejection-box" style={{ marginTop: 10 }}>
                <b>Direktor qaytarish sababi:</b> {detail.returned_reason}
              </div>
            )}

            <section className="block">
              <h3>1. Asl murojaat va AI transkripsiyasi (o‘zgartirilmaydi)</h3>
              {detail.incident_location && <p><b>Voqea joyi</b> · {detail.incident_location}</p>}
              <p>
                <b>{detail.title}</b>
              </p>
              <p className="note">{detail.original_complaint_text}</p>
              {detail.call?.transcription && (
                <div className="transcript-box">
                  <b>Nutq transkripsiyasi:</b>
                  <p className="preline">{detail.call.transcription}</p>
                </div>
              )}
              {detail.ai_analysis && (
                <div className="note">
                  <b>AI tahlili (Ishonch: {Math.round(detail.ai_analysis.confidence * 100)}%):</b>{' '}
                  {detail.ai_analysis.routing_reason}
                </div>
              )}
              <div className="row-gap" style={{ marginTop: 8 }}>
                <PdfButton complaintId={detail.id} label="PDF ni ochish" onError={onError} />
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      await api.generatePdfVersion(detail.id, 'MANAGER_REVIEWED');
                      await load();
                      onUpdated('Yangi PDF versiyasi yaratildi');
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  <Icon.RefreshCw size={14} /> PDF ni yangilash
                </button>
              </div>
            </section>

            <section className="block">
              <h3>2. Tasniflash, hudud va mas’ul tashkilotni tekshirish</h3>
              <div className="kv-grid">
                <label className="field-label">
                  Asosiy kategoriya
                  <select
                    value={categoryId}
                    onChange={(e) => {
                      setCategoryId(e.target.value);
                      setSubcategoryId('');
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
                  <select value={subcategoryId} onChange={(e) => setSubcategoryId(e.target.value)}>
                    <option value="">Tanlang...</option>
                    {subcategories.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name_uz}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field-label">
                  Viloyat
                  <select
                    value={regionId}
                    onChange={(e) => {
                      setRegionId(e.target.value);
                      setDistrictId('');
                      setMahallaId('');
                    }}
                  >
                    <option value="">Tanlang...</option>
                    {regions.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name_uz}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field-label">
                  Tuman / shahar
                  <select
                    value={districtId}
                    disabled={!regionId}
                    onChange={(e) => {
                      setDistrictId(e.target.value);
                      setMahallaId('');
                    }}
                  >
                    <option value="">Tanlang...</option>
                    {districts.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name_uz}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field-label">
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

                <label className="field-label">
                  Ustuvorlik
                  <select value={priority} onChange={(e) => setPriority(e.target.value)}>
                    {PRIORITY_OPTIONS.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <label className="field-label">
                Asosiy mas’ul tashkilot
                <select value={primaryOrgId} onChange={(e) => setPrimaryOrgId(e.target.value)}>
                  <option value="">Belgilanmagan</option>
                  {organizations
                    .filter((o) => o.is_active)
                    .map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.official_name}
                      </option>
                    ))}
                </select>
              </label>

              {detail.routing_decisions.length > 0 && (
                <p className="hint-text">
                  <b>Yo‘naltirish izohi:</b> {detail.routing_decisions[0].explanation}
                </p>
              )}
            </section>

            <section className="block">
              <h3>3. Menejer matni va rasmiy tushuntirish</h3>
              <label className="field-label">
                Menejer tahrirlagan matn
                <textarea
                  value={managerEditedText}
                  onChange={(e) => setManagerEditedText(e.target.value)}
                  placeholder="Murojaatning tuzatilgan yoki aniqlashtirilgan bayoni..."
                />
              </label>
              <label className="field-label">
                Tashkilotga yuboriladigan rasmiy tushuntirish xati
                <textarea
                  value={managerFormalText}
                  onChange={(e) => setManagerFormalText(e.target.value)}
                  placeholder="Direktor tasdig‘i va rasmiy yuborish uchun asosnoma matni..."
                />
              </label>
              <button type="button" className="secondary" disabled={busy} onClick={saveReview}>
                <Icon.Save size={15} /> O‘zgarishlarni saqlash va PDF yangilash
              </button>
            </section>

            <section className="block">
              <h3>4. Ilova hujjatlar va PDF versiyalar tarixi</h3>
              <input type="file" accept=".pdf,.docx,.doc,.jpg,.jpeg,.png,.txt" onChange={handleFileUpload} />
              {detail.attachments.length > 0 && (
                <div className="modal-list" style={{ marginTop: 8 }}>
                  {detail.attachments.map((att) => (
                    <div key={att.id} className="modal-list-item">
                      <span>
                        {att.file_name} <small>({Math.round(att.file_size / 1024)} KB)</small>
                      </span>
                      <div className="row-gap">
                        <button
                          type="button"
                          className="secondary"
                          onClick={() => api.downloadAttachment(detail.id, att.id, att.file_name)}
                        >
                          Yuklash
                        </button>
                        <button
                          type="button"
                          className="secondary"
                          onClick={async () => {
                            await api.deleteAttachment(detail.id, att.id);
                            await load();
                          }}
                        >
                          O‘chirish
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="modal-list" style={{ marginTop: 10 }}>
                {detail.document_versions.map((v) => (
                  <div key={v.id} className="modal-list-item">
                    <span>
                      <b>v{v.version}</b> ({v.version_stage}) — {v.file_name}
                    </span>
                    <div className="row-gap">
                      <PdfButton complaintId={detail.id} version={v.version} label="Ochish" onError={onError} />
                      <button
                        type="button"
                        className="secondary"
                        onClick={() => api.downloadComplaintPdf(detail.id, v.file_name, v.version)}
                      >
                        Yuklash
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            <section className="block">
              <h3>5. Rahbarga tasdiqlash uchun yuborish</h3>
              <div className="status-summary-box">
                <div>
                  <span>Joriy rasmiy holat (direktor tasdig‘isiz o‘zgarmaydi):</span>
                  {badge(detail.status)}
                </div>
                {pendingReq && (
                  <div className="pending-callout">
                    <div className="row-between">
                      {badge('PENDING_APPROVAL')}
                      <small>{formatDateTime(pendingReq.created_at)}</small>
                    </div>
                    <p>
                      Taklif etilgan holat: <b>{pendingReq.proposed_status}</b>
                    </p>
                    <p className="note">{pendingReq.manager_note}</p>
                  </div>
                )}
              </div>

              <label className="field-label">
                Taklif etilayotgan holat
                <select
                  value={proposedStatus}
                  disabled={Boolean(pendingReq) || busy}
                  onChange={(e) => setProposedStatus(e.target.value)}
                >
                  {COMPLAINT_STATUSES.map((x) => (
                    <option key={x} value={x}>
                      {x}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field-label">
                Direktorga qayd / izoh
                <textarea
                  placeholder="Direktor ko‘rib chiqishi uchun izoh kiriting..."
                  value={note}
                  disabled={Boolean(pendingReq) || busy}
                  onChange={(e) => setNote(e.target.value)}
                />
              </label>

              <div className="row-gap">
                <button className="primary" disabled={Boolean(pendingReq) || busy} onClick={submitToDirector}>
                  <Icon.Send size={15} /> {busy ? 'Yuborilmoqda...' : 'Rahbarga tasdiqlash uchun yuborish'}
                </button>
                <button className="secondary" disabled={Boolean(pendingReq) || busy} onClick={submitToDirector}>
                  Qayd qo‘shish
                </button>
              </div>
            </section>

            <section className="block">
              <h3>6. Tasdiqlash so‘rovlari tarixi</h3>
              {detail.approval_requests.length === 0 ? (
                <p className="muted">Hali tasdiqlash so‘rovi yuborilmagan.</p>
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
                        <b>Direktor izohi:</b> {r.rejection_reason}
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

function CallDetailDrawer({
  call,
  onClose,
  onOpenComplaint,
}: {
  call: CallItem;
  onClose: () => void;
  onOpenComplaint: (id: string) => void;
}) {
  return (
    <div className="overlay" onMouseDown={onClose}>
      <aside className="detail" onMouseDown={(e) => e.stopPropagation()}>
        <div className="detail-head">
          <div>
            <span>QO‘NG‘IROQ MA'LUMOTLARI</span>
            <h2>{call.id.slice(0, 8).toUpperCase()}</h2>
          </div>
          <button className="icon" onClick={onClose}>
            <Icon.X />
          </button>
        </div>
        <div className="person">
          <div className="avatar big">
            {call.caller_name
              .split(' ')
              .map((x) => x[0])
              .join('')
              .slice(0, 2)}
          </div>
          <div>
            <h3>{call.caller_name}</h3>
            <p>
              {call.caller_phone} · {call.region}
            </p>
          </div>
        </div>
        <section className="block">
          <h3>Qo‘ng‘iroq tafsilotlari</h3>
          <p>
            {formatDateTime(call.started_at)} · Davomiyligi: {formatDuration(call.duration_seconds)}
          </p>
          <p>Holat: {badge(call.status)}</p>
          {call.complaint_id && (
            <button className="secondary" onClick={() => onOpenComplaint(call.complaint_id!)}>
              Bog‘liq murojaat ({call.complaint_number}) →
            </button>
          )}
        </section>
        <section className="block">
          <h3>Audio yozuv</h3>
          <div className="audio">
            <Icon.Info size={17} />
            <span>{call.telephony_mode === 'asterisk' ? 'Asterisk audio yozuvi' : 'Demo rejim — jonli audio ulanmagan.'}</span>
          </div>
        </section>
        <section className="block">
          <h3>Nutq transkripsiyasi</h3>
          <p className="preline">{call.transcription || 'Transkripsiya mavjud emas'}</p>
        </section>
        <section className="block">
          <h3>AI xulosasi</h3>
          <p>{call.ai_summary || 'AI xulosasi mavjud emas'}</p>
        </section>
      </aside>
    </div>
  );
}

function CitizenProfileModal({
  citizen,
  complaints,
  calls,
  onClose,
  onOpenComplaint,
  onError,
}: {
  citizen: CitizenItem;
  complaints: ComplaintItem[];
  calls: CallItem[];
  onClose: () => void;
  onOpenComplaint: (id: string) => void;
  onError: (m: string) => void;
}) {
  const [passport, setPassport] = useState<string | null>(null);

  return (
    <div className="overlay center-modal" onMouseDown={onClose}>
      <div className="form wide-modal" onMouseDown={(e) => e.stopPropagation()}>
        <div className="detail-head">
          <div>
            <span>FUQARO PROFILI</span>
            <h2>{citizen.full_name}</h2>
          </div>
          <button type="button" className="icon" onClick={onClose}>
            <Icon.X />
          </button>
        </div>
        <p className="muted">
          {citizen.phone} · {citizen.region} {citizen.district} {citizen.mahalla ? `· ${citizen.mahalla}` : ''}
        </p>
        <div className="row-gap" style={{ marginBottom: 12 }}>
          <span>
            Pasport: <b>{passport || displayValue(citizen.passport_masked)}</b>
          </span>
          {!passport && (
            <button
              type="button"
              className="secondary"
              onClick={async () => {
                try {
                  const res = await api.getCitizenPassport(citizen.id);
                  setPassport(res.passport_number);
                } catch (err) {
                  onError(err instanceof Error ? err.message : 'Ruxsat yo‘q');
                }
              }}
            >
              To‘liq pasportni ko‘rish (audit)
            </button>
          )}
        </div>
        <h4>Murojaatlar ({complaints.length})</h4>
        <div className="modal-list">
          {complaints.length === 0 ? (
            <p className="muted">Murojaatlar yo‘q</p>
          ) : (
            complaints.map((c) => (
              <div key={c.id} className="modal-list-item" onClick={() => onOpenComplaint(c.id)}>
                <b>{c.complaint_number}</b>
                <span>{c.title}</span>
                {badge(c.status)}
              </div>
            ))
          )}
        </div>
        <h4>Qo‘ng‘iroqlar ({calls.length})</h4>
        <div className="modal-list">
          {calls.length === 0 ? (
            <p className="muted">Qo‘ng‘iroqlar yo‘q</p>
          ) : (
            calls.map((c) => (
              <div key={c.id} className="modal-list-item">
                <b>{formatDateTime(c.started_at)}</b>
                <span>{formatDuration(c.duration_seconds)}</span>
                {badge(c.status)}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

function CreateCitizenModal({
  regions,
  onClose,
  onSaved,
  onError,
}: {
  regions: RegionItem[];
  onClose: () => void;
  onSaved: () => void;
  onError: (m: string) => void;
}) {
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [phone, setPhone] = useState('');
  const [passport, setPassport] = useState('');
  const [regionId, setRegionId] = useState('');
  const [districtId, setDistrictId] = useState('');
  const [districts, setDistricts] = useState<DistrictItem[]>([]);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setDistrictId('');
    if (!regionId) {
      setDistricts([]);
      return;
    }
    api.listDistricts(regionId).then(setDistricts).catch(() => setDistricts([]));
  }, [regionId]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.createCitizen({
        first_name: firstName,
        last_name: lastName,
        full_name: `${firstName} ${lastName}`.trim(),
        phone,
        passport_number: passport,
        region_id: regionId || null,
        district_id: districtId || null,
      });
      onSaved();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Saqlashda xatolik');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="overlay center-modal" onMouseDown={onClose}>
      <form className="form" onSubmit={submit} onMouseDown={(e) => e.stopPropagation()}>
        <div className="detail-head">
          <h2>Yangi fuqaro</h2>
          <button type="button" className="icon" onClick={onClose}>
            <Icon.X />
          </button>
        </div>
        <label>
          Ism *
          <input required value={firstName} onChange={(e) => setFirstName(e.target.value)} />
        </label>
        <label>
          Familiya *
          <input required value={lastName} onChange={(e) => setLastName(e.target.value)} />
        </label>
        <label>
          Telefon raqami *
          <input required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+998901234567" />
        </label>
        <label>
          Pasport / ID (shifrlanib saqlanadi)
          <input value={passport} onChange={(e) => setPassport(e.target.value)} placeholder="AA1234567" />
        </label>
        <label>
          Viloyat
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
          Tuman / shahar
          <select value={districtId} disabled={!regionId} onChange={(e) => setDistrictId(e.target.value)}>
            <option value="">Tanlang...</option>
            {districts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name_uz}
              </option>
            ))}
          </select>
        </label>
        <div className="form-actions">
          <button type="button" className="secondary" onClick={onClose}>
            Bekor qilish
          </button>
          <button className="primary" disabled={saving}>
            {saving ? 'Saqlanmoqda...' : 'Saqlash'}
          </button>
        </div>
      </form>
    </div>
  );
}

function exportCSV(filename: string, rows: unknown[]) {
  const arr = rows as Record<string, unknown>[];
  if (!arr.length) return;
  const keys = Object.keys(arr[0]);
  const lines = [
    keys.join(','),
    ...arr.map((row) => keys.map((k) => `"${String(row[k] ?? '').replaceAll('"', '""')}"`).join(',')),
  ];
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' }));
  a.download = filename;
  a.click();
}
