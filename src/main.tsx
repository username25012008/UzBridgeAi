import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import * as Icon from 'lucide-react';
import {
  api,
  clearSession,
  createRealtimeSocket,
  getStoredTokens,
  getStoredUser,
  saveSession,
} from './api';
import { LoginPage } from './components/LoginPage';
import { AccessDenied, roleLabel } from './components/SharedUI';
import { DIRECTOR_NAV, DirectorPortal } from './roles/DirectorPortal';
import { MANAGER_NAV, ManagerPortal } from './roles/ManagerPortal';
import { OPERATOR_NAV, OperatorPortal } from './roles/OperatorPortal';
import type { AuthUser, CallItem, NotificationItem, Role } from './types';
import routes from './routes.json';
import './styles.css';

const portalPaths = new Set([...routes.other, ...Object.values(routes.operator), ...Object.values(routes.manager), ...Object.values(routes.director)]);

function browserPath() {
  const path = window.location.pathname.replace(/\/+$/, '') || '/';
  return path === '/index.html' ? '/' : path;
}

function defaultPathForRole(role: Role): string {
  if (role === 'OPERATOR') return '/operator/dashboard';
  if (role === 'DIRECTOR') return '/director/dashboard';
  return '/manager/dashboard';
}

function requiredRoleForPath(path: string): Role[] | null {
  if (path.startsWith('/operator')) return ['OPERATOR'];
  if (path.startsWith('/director') || path.startsWith('/settings/routing')) return ['DIRECTOR'];
  if (path.startsWith('/manager')) return ['REGIONAL_MANAGER'];
  if (path.startsWith('/organizations')) return ['REGIONAL_MANAGER', 'DIRECTOR'];
  return null;
}

function App() {
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser());
  const [booting, setBooting] = useState(true);
  const [path, setPath] = useState<string>(browserPath);
  const [query, setQuery] = useState('');
  const [dark, setDark] = useState(false);
  const [compact, setCompact] = useState(false);
  const [notice, setNotice] = useState('');
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [incomingPopupCall, setIncomingPopupCall] = useState<CallItem | null>(null);

  const navigate = useCallback((nextPath: string) => {
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, '', nextPath);
    }
    setPath(nextPath);
    setQuery('');
  }, []);

  const toast = useCallback((msg: string) => {
    setNotice(msg);
    window.setTimeout(() => setNotice((cur) => (cur === msg ? '' : cur)), 3500);
  }, []);

  useEffect(() => {
    const onPop = () => setPath(browserPath());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  // Verify persisted session on mount
  useEffect(() => {
    const { access, refresh } = getStoredTokens();
    if (!access) {
      setUser(null);
      setBooting(false);
      return;
    }
    api
      .me()
      .then((meUser) => {
        setUser(meUser);
        if (refresh) saveSession(access, refresh, meUser);
        if (path === '/' || path === '/login') {
          navigate(defaultPathForRole(meUser.role));
        }
      })
      .catch(() => {
        clearSession();
        setUser(null);
      })
      .finally(() => setBooting(false));
  }, []);

  const fetchNotifications = useCallback(async () => {
    if (!user) return;
    try {
      const res = await api.listNotifications();
      setNotifications(res.items);
      setUnreadCount(res.unread_count);
    } catch {
      // ignore transient error
    }
  }, [user]);

  // WebSocket + polling fallback for real-time updates
  useEffect(() => {
    if (!user) return;
    fetchNotifications();
    const poll = window.setInterval(fetchNotifications, 15000);
    const disconnect = createRealtimeSocket((event, data) => {
      if (
        event === 'approval.request.created' ||
        event === 'approval.request.approved' ||
        event === 'approval.request.rejected' ||
        event === 'complaint.status.changed' ||
        event === 'complaint.created' ||
        event === 'complaint.ai.classified' ||
        event === 'complaint.routed' ||
        event === 'complaint.needs_manual_review' ||
        event === 'complaint.assigned' ||
        event === 'complaint.pdf.ready' ||
        event === 'complaint.manager_reviewed' ||
        event === 'complaint.approval.submitted' ||
        event === 'complaint.approved' ||
        event === 'complaint.rejected' ||
        event === 'complaint.returned' ||
        event === 'complaint.dispatched' ||
        event === 'complaint.dispatch_failed'
      ) {
        fetchNotifications();
        setRefreshSignal((s) => s + 1);
        if ((event === 'approval.request.created' || event === 'complaint.approval.submitted') && user.role === 'DIRECTOR') {
          toast('Yangi tasdiqlash so‘rovi kelib tushdi');
        } else if ((event === 'approval.request.approved' || event === 'complaint.approved') && user.role === 'REGIONAL_MANAGER') {
          toast("Murojaat bo'yicha qayd direktor tomonidan tasdiqlandi");
        } else if ((event === 'approval.request.rejected' || event === 'complaint.rejected') && user.role === 'REGIONAL_MANAGER') {
          toast(`Qayd rad etildi: ${String(data.reason || '')}`);
        } else if (event === 'complaint.returned' && user.role === 'REGIONAL_MANAGER') {
          toast(`Murojaat qaytarildi: ${String(data.reason || '')}`);
        } else if (event === 'complaint.needs_manual_review' && user.role === 'REGIONAL_MANAGER') {
          toast('Yangi murojaat qo‘lda tasniflash yoki tashkilot tanlashni kutmoqda');
        }
      } else if (event === 'operator.call.incoming' && user.role === 'OPERATOR') {
        setIncomingPopupCall(data as unknown as CallItem);
        fetchNotifications();
        setRefreshSignal((s) => s + 1);
        toast(`Kiruvchi qo‘ng‘iroq: ${String(data.caller_name || data.phone || '')}`);
      } else if (event === 'operator.call.updated') {
        setRefreshSignal((s) => s + 1);
      }
    });
    return () => {
      window.clearInterval(poll);
      disconnect();
    };
  }, [user, fetchNotifications, toast]);

  const navItems = useMemo(() => {
    if (!user) return [];
    if (user.role === 'OPERATOR') return OPERATOR_NAV;
    if (user.role === 'DIRECTOR') return DIRECTOR_NAV;
    return MANAGER_NAV;
  }, [user]);

  const currentNav = useMemo(() => {
    return navItems.find((n) => path.startsWith(n.path)) || navItems[0];
  }, [navItems, path]);

  if (booting) {
    return <div className="loading-screen">UzBridge AI yuklanmoqda...</div>;
  }

  if (!portalPaths.has(path)) {
    return <main className="not-found">
      <section>
        <div className="not-found-brand"><Icon.Headphones size={22} /> UzBridge AI</div>
        <strong aria-hidden="true">404</strong>
        <h1>Sahifa topilmadi</h1>
        <p>Havola eskirgan yoki manzil xato yozilgan bo‘lishi mumkin.</p>
        <a href="/"><Icon.ArrowLeft size={18} /> Bosh sahifaga qaytish</a>
      </section>
    </main>;
  }

  if (!user) {
    return (
      <LoginPage
        onSuccess={(loggedIn) => {
          setUser(loggedIn);
          const allowed = requiredRoleForPath(path);
          navigate(allowed?.includes(loggedIn.role) ? path : defaultPathForRole(loggedIn.role));
          toast(`Xush kelibsiz, ${loggedIn.full_name}`);
        }}
      />
    );
  }

  const requiredRoles = requiredRoleForPath(path);
  const accessDenied = requiredRoles !== null && !requiredRoles.includes(user.role);

  // Redirect bare root or /login to user's dashboard
  if (path === '/' || path === '/login') {
    const target = defaultPathForRole(user.role);
    window.history.replaceState({}, '', target);
    setPath(target);
  }

  const handleLogout = async () => {
    await api.logout();
    setUser(null);
    setNotifications([]);
    setUnreadCount(0);
    setIncomingPopupCall(null);
    navigate('/login');
  };

  const handleMarkRead = async (id: string) => {
    await api.markNotificationRead(id);
    fetchNotifications();
  };

  const handleMarkAllRead = async () => {
    await api.markAllNotificationsRead();
    fetchNotifications();
    toast('Barcha bildirishnomalar o‘qilgan deb belgilandi');
  };

  const notifPath =
    user.role === 'DIRECTOR'
      ? '/director/notifications'
      : user.role === 'OPERATOR'
      ? '/operator/incoming'
      : '/manager/notifications';

  return (
    <div className={dark ? 'app dark' : 'app'}>
      <aside className={compact ? 'sidebar compact' : 'sidebar'}>
        <div className="brand">
          <div className="logo">U</div>
          {!compact && (
            <span>
              UzBridge <b>AI</b>
            </span>
          )}
          <button onClick={() => setCompact(!compact)} title="Yon panelni yig‘ish">
            <Icon.PanelLeftClose size={18} />
          </button>
        </div>

        <nav>
          {navItems.map((item) => {
            const I = item.icon;
            const active = !accessDenied && path.startsWith(item.path);
            return (
              <button
                key={item.id}
                className={active ? 'active' : ''}
                onClick={() => navigate(item.path)}
                title={item.label}
              >
                <I size={19} />
                {!compact && <span>{item.label}</span>}
              </button>
            );
          })}
        </nav>

        <div className="user">
          <div className="avatar">
            {user.full_name
              .split(' ')
              .map((x) => x[0])
              .join('')
              .slice(0, 2)
              .toUpperCase()}
          </div>
          {!compact && (
            <div className="user-info">
              <b>{user.full_name}</b>
              <small>{roleLabel(user.role)}</small>
            </div>
          )}
          <button className="logout-btn" onClick={handleLogout} title="Chiqish">
            <Icon.LogOut size={16} />
          </button>
        </div>
      </aside>

      <main>
        <header>
          <div>
            <div className="crumb">
              UzBridge AI / {roleLabel(user.role)} / {accessDenied ? 'Ruxsat rad etildi' : currentNav?.label}
            </div>
            <h1>{accessDenied ? 'Kirish rad etildi' : currentNav?.label}</h1>
          </div>

          <div className="header-actions">
            <div className="search">
              <Icon.Search size={18} />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Qidirish..."
              />
            </div>

            <span className="demo">
              <i /> {import.meta.env.VITE_APP_MODE === 'production' ? 'LIVE' : 'DEMO MODE'}
            </span>

            <button
              className="icon"
              onClick={() => navigate(notifPath)}
              title="Bildirishnomalar"
            >
              <Icon.Bell size={19} />
              {unreadCount > 0 && <em>{unreadCount}</em>}
            </button>

            <button className="icon" onClick={() => setDark(!dark)} title="Tungi rejim">
              {dark ? <Icon.Sun size={19} /> : <Icon.Moon size={19} />}
            </button>
          </div>
        </header>

        {accessDenied ? (
          <AccessDenied
            currentRole={user.role}
            attemptedPath={path}
            onGoHome={() => navigate(defaultPathForRole(user.role))}
          />
        ) : user.role === 'REGIONAL_MANAGER' ? (
          <ManagerPortal
            user={user}
            onUserUpdated={setUser}
            currentPath={path}
            navigate={navigate}
            query={query}
            dark={dark}
            setDark={setDark}
            notifications={notifications}
            onMarkRead={handleMarkRead}
            onMarkAllRead={handleMarkAllRead}
            toast={toast}
            refreshSignal={refreshSignal}
          />
        ) : user.role === 'OPERATOR' ? (
          <OperatorPortal
            user={user}
            onUserUpdated={setUser}
            currentPath={path}
            navigate={navigate}
            query={query}
            toast={toast}
            refreshSignal={refreshSignal}
            incomingPopupCall={incomingPopupCall}
            onClearIncomingPopup={() => setIncomingPopupCall(null)}
          />
        ) : (
          <DirectorPortal
            user={user}
            onUserUpdated={setUser}
            currentPath={path}
            navigate={navigate}
            query={query}
            notifications={notifications}
            onMarkRead={handleMarkRead}
            onMarkAllRead={handleMarkAllRead}
            toast={toast}
            refreshSignal={refreshSignal}
          />
        )}
      </main>

      {notice && (
        <div className="toast">
          <Icon.CheckCircle2 size={18} />
          <span>{notice}</span>
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
