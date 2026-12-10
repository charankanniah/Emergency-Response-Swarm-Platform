import { useState } from 'react';
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  Bell,
  Bot,
  Compass,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Map as MapIcon,
  Menu,
  Moon,
  Navigation,
  Package,
  Radio,
  Route as RouteIcon,
  Search,
  ShieldCheck,
  Sun,
  Truck,
  User as UserIcon,
  Users,
  X,
} from 'lucide-react';
import { apiFetch, useSseStream } from '../api';
import { useAppStore } from '../store';
import type { NotificationItem, Role, SwarmStatus } from '../types';

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  roles: Role[];
}

const NAV_ITEMS: NavItem[] = [
  { to: '/dashboard', label: 'Command Center', icon: LayoutDashboard, roles: ['ADMIN', 'COORDINATOR'] },
  { to: '/driver', label: 'Driver Console', icon: Navigation, roles: ['DRIVER', 'ADMIN'] },
  { to: '/requests', label: 'Relief Requests', icon: Compass, roles: ['REQUESTER', 'COORDINATOR', 'ADMIN'] },
  { to: '/map', label: 'Live Map', icon: MapIcon, roles: ['ADMIN', 'COORDINATOR', 'DRIVER', 'REQUESTER'] },
  { to: '/orders', label: 'Orders & Dispatch', icon: Truck, roles: ['ADMIN', 'COORDINATOR', 'DRIVER'] },
  { to: '/routes', label: 'Route Planner', icon: RouteIcon, roles: ['ADMIN', 'COORDINATOR'] },
  { to: '/inventory', label: 'Inventory', icon: Package, roles: ['ADMIN', 'COORDINATOR'] },
  { to: '/fleet', label: 'Fleet', icon: Activity, roles: ['ADMIN', 'COORDINATOR', 'DRIVER'] },
  { to: '/agents', label: 'Swarm Agents', icon: Bot, roles: ['ADMIN', 'COORDINATOR'] },
  { to: '/alerts', label: 'Alerts', icon: AlertTriangle, roles: ['ADMIN', 'COORDINATOR', 'DRIVER', 'REQUESTER'] },
  { to: '/users', label: 'Admin Users', icon: Users, roles: ['ADMIN'] },
  { to: '/profile', label: 'Profile & Settings', icon: UserIcon, roles: ['ADMIN', 'COORDINATOR', 'DRIVER', 'REQUESTER'] },
];

export function SeverityBadge({ severity }: { severity: string }) {
  const s = severity.toUpperCase();
  const cls =
    s === 'CRITICAL'
      ? 'bg-red-100 text-red-800 border-red-300 dark:bg-red-950 dark:text-red-200 dark:border-red-800'
      : s === 'HIGH'
      ? 'bg-orange-100 text-orange-800 border-orange-300 dark:bg-orange-950 dark:text-orange-200 dark:border-orange-800'
      : s === 'MEDIUM'
      ? 'bg-amber-100 text-amber-800 border-amber-300 dark:bg-amber-950 dark:text-amber-200 dark:border-amber-800'
      : 'bg-sky-100 text-sky-800 border-sky-300 dark:bg-sky-950 dark:text-sky-200 dark:border-sky-800';
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${cls}`}>{s}</span>;
}

export function SkeletonCard() {
  return <div className="h-28 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />;
}

export function AppLayout() {
  useSseStream();
  const {
    user,
    logout,
    darkMode,
    toggleDarkMode,
    sseStatus,
    searchQuery,
    setSearchQuery,
    toasts,
    dismissToast,
    tourCompleted,
    completeTour,
    resetTour,
  } = useAppStore();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [tourStep, setTourStep] = useState(0);

  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data: notifications = [] } = useQuery({
    queryKey: ['notifications'],
    queryFn: () => apiFetch<NotificationItem[]>('/api/v1/notifications'),
    refetchInterval: 25000,
    enabled: !!user,
  });

  const { data: swarmStatus } = useQuery({
    queryKey: ['swarm-status'],
    queryFn: () => apiFetch<SwarmStatus>('/api/v1/swarm/status'),
    refetchInterval: 30000,
    enabled: !!user,
  });

  const markOneRead = useMutation({
    mutationFn: (id: number) => apiFetch(`/api/v1/notifications/${id}/read`, { method: 'POST' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  });

  const markAllRead = useMutation({
    mutationFn: () => apiFetch('/api/v1/notifications/read-all', { method: 'POST' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  });

  const unreadCount = notifications.filter((n) => !n.is_read).length;
  const visibleNav = NAV_ITEMS.filter((item) => user && item.roles.includes(user.role));

  const tourSteps = [
    { title: 'Welcome to ReliefGrid', body: 'This autonomous platform coordinates emergency supplies using 6 specialized AI swarm agents.' },
    { title: 'Live Connection & Mode', body: 'Watch the top bar for live SSE telemetry updates and whether agents are operating in Rules mode or AI mode.' },
    { title: 'Role-Based Workspace', body: 'Use the navigation menu to monitor the Live Map, submit Relief Requests, approve Dispatch Orders, or run the Driver Console.' },
  ];

  const llmMode = swarmStatus?.llm?.mode === 'ai' ? 'AI mode' : 'Rules mode';

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform dark:border-slate-800 dark:bg-slate-900 lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-200 px-4 dark:border-slate-800">
          <Link to="/" className="flex items-center gap-2 font-bold text-lg text-sky-600 dark:text-sky-400">
            <ShieldCheck className="h-6 w-6" />
            <span>ReliefGrid</span>
          </Link>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 lg:hidden dark:hover:bg-slate-800"
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Primary Navigation">
          {visibleNav.map((item) => {
            const active = location.pathname === item.to;
            const Icon = item.icon;
            return (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  active
                    ? 'bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300'
                    : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-3 dark:border-slate-800">
          <div className="mb-2 rounded-lg bg-slate-100 px-3 py-2 text-xs dark:bg-slate-800">
            <div className="font-semibold truncate">{user?.full_name}</div>
            <div className="text-slate-500 dark:text-slate-400">{user?.role}</div>
          </div>
          <button
            type="button"
            onClick={() => {
              logout();
              navigate('/login');
            }}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            <LogOut className="h-4 w-4" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-2 border-b border-slate-200 bg-white/95 px-3 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95 sm:px-6">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden dark:text-slate-300 dark:hover:bg-slate-800"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>

            <div className="relative hidden sm:block w-56 md:w-72">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search vehicles, orders, supplies..."
                aria-label="Global search"
                className="w-full rounded-lg border border-slate-300 bg-slate-50 py-1.5 pl-9 pr-3 text-sm focus:border-sky-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
                sseStatus === 'live'
                  ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                  : 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
              }`}
              title="Server-Sent Events realtime connection"
            >
              <Radio className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">{sseStatus === 'live' ? 'Live' : 'Reconnecting'}</span>
            </span>

            <span className="hidden md:inline-flex items-center rounded-full border border-slate-300 px-2.5 py-1 text-xs font-medium dark:border-slate-700">
              {llmMode}
            </span>

            <button
              type="button"
              onClick={toggleDarkMode}
              className="rounded-lg p-2 hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Toggle dark mode"
              title="Toggle theme"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <button
              type="button"
              onClick={() => setHelpOpen(true)}
              className="rounded-lg p-2 hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Help and documentation"
              title="Help"
            >
              <HelpCircle className="h-4 w-4" />
            </button>

            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((o) => !o)}
                className="relative rounded-lg p-2 hover:bg-slate-100 dark:hover:bg-slate-800"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 max-w-[90vw] rounded-xl border border-slate-200 bg-white p-3 shadow-xl dark:border-slate-700 dark:bg-slate-900">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-sm font-semibold">Notifications</span>
                    <button
                      type="button"
                      onClick={() => markAllRead.mutate()}
                      className="text-xs text-sky-600 hover:underline dark:text-sky-400"
                    >
                      Mark all read
                    </button>
                  </div>
                  <div className="max-h-72 space-y-2 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <p className="py-4 text-center text-xs text-slate-500">No notifications yet.</p>
                    ) : (
                      notifications.map((n) => (
                        <Link
                          key={n.id}
                          to={n.link || '/dashboard'}
                          onClick={() => {
                            if (!n.is_read) markOneRead.mutate(n.id);
                            setNotifOpen(false);
                          }}
                          className={`block rounded-lg border p-2 text-xs transition hover:bg-slate-50 dark:hover:bg-slate-800 ${
                            n.is_read
                              ? 'border-slate-200 dark:border-slate-800 opacity-75'
                              : 'border-sky-300 bg-sky-50/50 dark:border-sky-800 dark:bg-sky-950/30'
                          }`}
                        >
                          <div className="font-semibold">{n.title}</div>
                          <div className="mt-0.5 text-slate-600 dark:text-slate-400">{n.message}</div>
                        </Link>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 p-3 sm:p-6">
          <Outlet />
        </main>
      </div>

      {/* Onboarding Tour Banner/Modal */}
      {!tourCompleted && (
        <div className="fixed bottom-4 right-4 z-50 w-80 max-w-[92vw] rounded-xl border border-sky-300 bg-white p-4 shadow-2xl dark:border-sky-800 dark:bg-slate-900">
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wide text-sky-600 dark:text-sky-400">
                Quick Tour ({tourStep + 1}/{tourSteps.length})
              </div>
              <h3 className="mt-1 font-bold text-sm">{tourSteps[tourStep].title}</h3>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">{tourSteps[tourStep].body}</p>
            </div>
            <button type="button" onClick={completeTour} aria-label="Skip tour" className="text-slate-400 hover:text-slate-600">
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <button type="button" onClick={completeTour} className="text-xs text-slate-500 hover:underline">
              Skip
            </button>
            {tourStep < tourSteps.length - 1 ? (
              <button
                type="button"
                onClick={() => setTourStep((s) => s + 1)}
                className="rounded-lg bg-sky-600 px-3 py-1 text-xs font-semibold text-white hover:bg-sky-700"
              >
                Next
              </button>
            ) : (
              <button
                type="button"
                onClick={completeTour}
                className="rounded-lg bg-emerald-600 px-3 py-1 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                Finish
              </button>
            )}
          </div>
        </div>
      )}

      {/* Help Modal */}
      {helpOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold">ReliefGrid Field Guide</h2>
              <button type="button" onClick={() => setHelpOpen(false)} aria-label="Close help">
                <X className="h-5 w-5" />
              </button>
            </div>
            <ul className="mt-4 space-y-2 text-sm text-slate-600 dark:text-slate-300">
              <li><strong>Weather Sentinel:</strong> Fetches Open-Meteo rainfall &amp; wind gusts per zone and raises hazard alerts.</li>
              <li><strong>Route Planner:</strong> Evaluates OSRM routes and blocks ground transit through CRITICAL zones.</li>
              <li><strong>Order Coordinator:</strong> Matches requests to nearest stocked warehouses and batches nearby deliveries.</li>
              <li><strong>Driver Console:</strong> Mobile-first trip workflow with live GPS telemetry pings every 15 seconds.</li>
            </ul>
            <div className="mt-5 flex justify-between">
              <button
                type="button"
                onClick={() => {
                  resetTour();
                  setTourStep(0);
                  setHelpOpen(false);
                }}
                className="text-xs font-medium text-sky-600 hover:underline"
              >
                Restart Onboarding Tour
              </button>
              <button
                type="button"
                onClick={() => setHelpOpen(false)}
                className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white dark:bg-sky-600"
              >
                Got it
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Toast Stack */}
      <div className="fixed bottom-4 left-4 z-50 flex flex-col gap-2" aria-live="polite">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`flex items-center justify-between gap-3 rounded-xl px-4 py-2.5 text-sm font-medium shadow-lg ${
              t.type === 'error'
                ? 'bg-red-600 text-white'
                : t.type === 'success'
                ? 'bg-emerald-600 text-white'
                : t.type === 'warn'
                ? 'bg-amber-600 text-white'
                : 'bg-slate-900 text-white dark:bg-slate-800'
            }`}
          >
            <span>{t.title}</span>
            <button type="button" onClick={() => dismissToast(t.id)} aria-label="Dismiss notification">
              <X className="h-4 w-4" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
