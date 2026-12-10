import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertTriangle, Bot, CheckCircle2, Play, RefreshCw, ShieldAlert, Truck, UserPlus } from 'lucide-react';
import { apiFetch } from '../api';
import { SeverityBadge, SkeletonCard } from '../components/Layout';
import { MapBoard } from '../components/MapBoard';
import { useAppStore } from '../store';
import type {
  AgentEvent,
  Alert,
  DispatchOrder,
  Paginated,
  ReliefRequest,
  Role,
  SwarmStatus,
  User,
  Vehicle,
  Warehouse,
  Zone,
} from '../types';

function useMergedVehicles() {
  const overrides = useAppStore((s) => s.liveVehicleOverrides);
  const query = useQuery({
    queryKey: ['vehicles', 'live'],
    queryFn: () => apiFetch<Vehicle[]>('/api/v1/vehicles/live'),
    refetchInterval: 15000,
  });
  const merged = useMemo(
    () =>
      (query.data || []).map((v) => {
        const ov = overrides[v.id];
        if (!ov || ov._sseTs <= query.dataUpdatedAt) return v;
        const { _sseTs: _ignored, ...patch } = ov;
        return { ...v, ...patch };
      }),
    [query.data, query.dataUpdatedAt, overrides]
  );
  return { ...query, vehicles: merged };
}

export function DashboardPage() {
  const queryClient = useQueryClient();
  const { pushToast } = useAppStore();

  const { data: zones = [] } = useQuery({ queryKey: ['zones'], queryFn: () => apiFetch<Zone[]>('/api/v1/zones') });
  const { data: warehouses = [] } = useQuery({ queryKey: ['warehouses'], queryFn: () => apiFetch<Warehouse[]>('/api/v1/warehouses') });
  const { vehicles, isLoading: vehLoading } = useMergedVehicles();
  const { data: alertsPage } = useQuery({ queryKey: ['alerts'], queryFn: () => apiFetch<Paginated<Alert>>('/api/v1/alerts?active_only=true') });
  const { data: reqPage } = useQuery({ queryKey: ['requests'], queryFn: () => apiFetch<Paginated<ReliefRequest>>('/api/v1/requests') });
  const { data: ordPage } = useQuery({ queryKey: ['orders'], queryFn: () => apiFetch<Paginated<DispatchOrder>>('/api/v1/orders') });
  const { data: eventsPage } = useQuery({ queryKey: ['swarm-events'], queryFn: () => apiFetch<Paginated<AgentEvent>>('/api/v1/swarm/events?page_size=12') });
  const { data: swarmStatus } = useQuery({ queryKey: ['swarm-status'], queryFn: () => apiFetch<SwarmStatus>('/api/v1/swarm/status') });
  const { data: report } = useQuery({ queryKey: ['swarm-report'], queryFn: () => apiFetch<{ summary: string; mode: string; generated_at: string }>('/api/v1/swarm/report') });

  const runCycle = useMutation({
    mutationFn: () => apiFetch('/api/v1/swarm/run-cycle', { method: 'POST' }),
    onSuccess: () => {
      pushToast('Swarm cycle executed across all 6 agents', 'success');
      queryClient.invalidateQueries();
    },
    onError: (e: Error) => pushToast(e.message, 'error'),
  });

  const toggleSwarm = useMutation({
    mutationFn: (body: { autonomous_mode?: boolean; auto_approve?: boolean }) =>
      apiFetch('/api/v1/swarm/toggle', { method: 'POST', body: JSON.stringify(body) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['swarm-status'] });
      pushToast('Swarm configuration updated', 'info');
    },
  });

  const alerts = alertsPage?.items || [];
  const requests = reqPage?.items || [];
  const orders = ordPage?.items || [];
  const events = eventsPage?.items || [];

  const enRouteCount = vehicles.filter((v) => v.status === 'EN_ROUTE').length;
  const openReqsCount = requests.filter((r) => r.status === 'PENDING' || r.status === 'APPROVED').length;
  const activeOrdersCount = orders.filter((o) => o.status !== 'DELIVERED' && o.status !== 'CANCELLED').length;

  const zoneChartData = zones.map((z) => ({
    name: z.name.split(' ')[0],
    hazard: z.hazard_score,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold">Command Dashboard</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">Real-time multi-agent disaster logistics overview</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold dark:border-slate-700 dark:bg-slate-900">
            <input
              type="checkbox"
              checked={!!swarmStatus?.autonomous_mode}
              onChange={(e) => toggleSwarm.mutate({ autonomous_mode: e.target.checked })}
              className="accent-sky-600"
            />
            Autonomous Mode
          </label>
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold dark:border-slate-700 dark:bg-slate-900">
            <input
              type="checkbox"
              checked={!!swarmStatus?.auto_approve}
              onChange={(e) => toggleSwarm.mutate({ auto_approve: e.target.checked })}
              className="accent-emerald-600"
            />
            Auto-Approve
          </label>
          <button
            type="button"
            disabled={runCycle.isPending}
            onClick={() => runCycle.mutate()}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {runCycle.isPending ? 'Running Swarm...' : 'Run Swarm Cycle'}
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      {vehLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <SkeletonCard /><SkeletonCard /><SkeletonCard /><SkeletonCard />
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-xs font-semibold uppercase text-slate-500">Active Alerts</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="text-3xl font-bold text-red-600 dark:text-red-400">{alerts.length}</span>
              <AlertTriangle className="h-5 w-5 text-red-500" />
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-xs font-semibold uppercase text-slate-500">Vehicles En Route</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="text-3xl font-bold text-sky-600 dark:text-sky-400">{enRouteCount}/{vehicles.length}</span>
              <Truck className="h-5 w-5 text-sky-500" />
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-xs font-semibold uppercase text-slate-500">Pending Requests</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="text-3xl font-bold text-amber-600 dark:text-amber-400">{openReqsCount}</span>
              <ShieldAlert className="h-5 w-5 text-amber-500" />
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-xs font-semibold uppercase text-slate-500">Active Dispatches</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="text-3xl font-bold text-emerald-600 dark:text-emerald-400">{activeOrdersCount}</span>
              <CheckCircle2 className="h-5 w-5 text-emerald-500" />
            </div>
          </div>
        </div>
      )}

      {/* Map + Situation Report & Chart */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-bold">Operational Sector Map</h2>
              <span className="text-xs text-slate-500">Live SSE vehicle positions</span>
            </div>
            <MapBoard zones={zones} vehicles={vehicles} warehouses={warehouses} requests={requests} heightClass="h-80" />
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <h2 className="font-bold flex items-center gap-2"><Bot className="h-4 w-4 text-sky-500" /> AI Situation Report</h2>
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium dark:bg-slate-800">
                {report?.mode === 'ai' ? 'AI mode' : 'Rules mode'}
              </span>
            </div>
            <p className="mt-2 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
              {report?.summary || 'Generating situation report...'}
            </p>
          </div>
        </div>

        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 font-bold">Zone Hazard Scores (0–100)</h2>
            <div className="h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={zoneChartData}>
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="hazard" fill="#0284c7" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-2 font-bold">Active Alerts</h2>
            <div className="max-h-56 space-y-2 overflow-y-auto">
              {alerts.length === 0 ? (
                <p className="text-xs text-slate-500">All sectors clear.</p>
              ) : (
                alerts.map((a) => (
                  <div key={a.id} className="rounded-lg border border-slate-200 p-2.5 text-xs dark:border-slate-800">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{a.title}</span>
                      <SeverityBadge severity={a.severity} />
                    </div>
                    <p className="mt-1 text-slate-600 dark:text-slate-400">{a.message}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Agent Activity Feed (Explainability) */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 font-bold">Agent Activity Feed (Explainable Decisions)</h2>
        <div className="space-y-2">
          {events.map((ev) => (
            <div key={ev.id} className="flex flex-col gap-1 rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <span className="font-bold text-sky-600 dark:text-sky-400">{ev.agent_name}</span>{' '}
                <span className="font-medium">— {ev.action}</span>
                <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">{ev.reasoning}</p>
              </div>
              <span className="shrink-0 text-xs text-slate-400">{new Date(ev.created_at).toLocaleTimeString()}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function LiveMapPage() {
  const [layers, setLayers] = useState({ vehicles: true, warehouses: true, requests: true, zones: true, routes: true });
  const { data: zones = [] } = useQuery({ queryKey: ['zones'], queryFn: () => apiFetch<Zone[]>('/api/v1/zones') });
  const { data: warehouses = [] } = useQuery({ queryKey: ['warehouses'], queryFn: () => apiFetch<Warehouse[]>('/api/v1/warehouses') });
  const { vehicles } = useMergedVehicles();
  const { data: reqPage } = useQuery({ queryKey: ['requests'], queryFn: () => apiFetch<Paginated<ReliefRequest>>('/api/v1/requests') });

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold">Live Tactical Map</h1>
          <p className="text-sm text-slate-500">Toggle map layers and watch vehicles move in real time via SSE.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {(['vehicles', 'warehouses', 'requests', 'zones', 'routes'] as const).map((k) => (
            <label key={k} className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold capitalize dark:border-slate-700 dark:bg-slate-900">
              <input
                type="checkbox"
                checked={layers[k]}
                onChange={(e) => setLayers((prev) => ({ ...prev, [k]: e.target.checked }))}
                className="accent-sky-600"
              />
              {k}
            </label>
          ))}
        </div>
      </div>

      <MapBoard
        zones={zones}
        vehicles={vehicles}
        warehouses={warehouses}
        requests={reqPage?.items || []}
        layers={layers}
        heightClass="h-[520px]"
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {vehicles.map((v) => (
          <div key={v.id} className="rounded-xl border border-slate-200 bg-white p-3 text-xs dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between font-bold">
              <span>{v.callsign}</span>
              <span className={v.status === 'EN_ROUTE' ? 'text-sky-600' : v.status === 'OFFLINE' ? 'text-red-500' : 'text-slate-500'}>{v.status}</span>
            </div>
            <div className="mt-1 text-slate-500">
              Lat {v.lat.toFixed(4)}, Lon {v.lon.toFixed(4)} • {v.speed_kmh} km/h
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function AlertsPage() {
  const { user, pushToast } = useAppStore();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState('');
  const [severity, setSeverity] = useState<'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'>('HIGH');
  const [zoneId, setZoneId] = useState<string>('');
  const [message, setMessage] = useState('');

  const { data: alertsPage } = useQuery({ queryKey: ['alerts', 'all'], queryFn: () => apiFetch<Paginated<Alert>>('/api/v1/alerts') });
  const { data: zones = [] } = useQuery({ queryKey: ['zones'], queryFn: () => apiFetch<Zone[]>('/api/v1/zones') });

  const createAlert = useMutation({
    mutationFn: () =>
      apiFetch('/api/v1/alerts', {
        method: 'POST',
        body: JSON.stringify({ title, severity, zone_id: zoneId ? Number(zoneId) : null, category: 'HAZARD', message }),
      }),
    onSuccess: () => {
      setTitle('');
      setMessage('');
      queryClient.invalidateQueries({ queryKey: ['alerts'] });
      queryClient.invalidateQueries({ queryKey: ['zones'] });
      pushToast('Alert published', 'warn');
    },
    onError: (e: Error) => pushToast(e.message, 'error'),
  });

  const toggleActive = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      apiFetch(`/api/v1/alerts/${id}`, { method: 'PATCH', body: JSON.stringify({ is_active }) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['alerts'] });
      queryClient.invalidateQueries({ queryKey: ['zones'] });
    },
  });

  const refreshWx = useMutation({
    mutationFn: () => apiFetch('/api/v1/weather/refresh', { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['alerts'] });
      queryClient.invalidateQueries({ queryKey: ['zones'] });
      pushToast('Weather Sentinel pulled latest Open-Meteo telemetry', 'success');
    },
  });

  const canManage = user?.role === 'ADMIN' || user?.role === 'COORDINATOR';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Hazard Alerts &amp; Weather</h1>
          <p className="text-sm text-slate-500">Live Open-Meteo alerts and manual coordinator advisories</p>
        </div>
        {canManage && (
          <button
            type="button"
            onClick={() => refreshWx.mutate()}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900"
          >
            <RefreshCw className="h-4 w-4" /> Refresh Open-Meteo
          </button>
        )}
      </div>

      {canManage && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createAlert.mutate();
          }}
          className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-4"
        >
          <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Alert title" className="rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 sm:col-span-2" />
          <select value={severity} onChange={(e) => setSeverity(e.target.value as 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL')} className="rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800">
            <option value="LOW">LOW</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="HIGH">HIGH</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>
          <select value={zoneId} onChange={(e) => setZoneId(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800">
            <option value="">All Sectors</option>
            {zones.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}
          </select>
          <input required value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Detailed guidance..." className="rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 sm:col-span-3" />
          <button type="submit" className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700">
            Publish Alert
          </button>
        </form>
      )}

      <div className="space-y-3">
        {(alertsPage?.items || []).map((a) => (
          <div key={a.id} className="flex flex-col justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 sm:flex-row sm:items-center">
            <div>
              <div className="flex items-center gap-2">
                <SeverityBadge severity={a.severity} />
                <span className="font-bold">{a.title}</span>
                {!a.is_active && <span className="text-xs text-slate-400">(Resolved)</span>}
              </div>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{a.message}</p>
            </div>
            {canManage && (
              <button
                type="button"
                onClick={() => toggleActive.mutate({ id: a.id, is_active: !a.is_active })}
                className="shrink-0 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                {a.is_active ? 'Resolve' : 'Reopen'}
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export function ProfilePage() {
  const { user, setUser, darkMode, toggleDarkMode, resetTour, pushToast } = useAppStore();
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [phone, setPhone] = useState(user?.phone || '');

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const updated = await apiFetch<User>('/api/v1/auth/me', {
        method: 'PATCH',
        body: JSON.stringify({ full_name: fullName, phone }),
      });
      setUser(updated);
      pushToast('Profile saved', 'success');
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : 'Save failed', 'error');
    }
  };

  return (
    <div className="mx-auto max-w-xl space-y-6">
      <h1 className="text-2xl font-bold">Profile &amp; Settings</h1>
      <form onSubmit={save} className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <div>
          <label className="text-xs font-semibold uppercase text-slate-500">Email &amp; Role</label>
          <div className="mt-1 text-sm font-medium">{user?.email} ({user?.role})</div>
        </div>
        <div>
          <label className="block text-sm font-medium">Full Name</label>
          <input value={fullName} onChange={(e) => setFullName(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
        </div>
        <div>
          <label className="block text-sm font-medium">Phone</label>
          <input value={phone} onChange={(e) => setPhone(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
        </div>
        <button type="submit" className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-700">
          Save Profile
        </button>
      </form>

      <div className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <button type="button" onClick={toggleDarkMode} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold dark:border-slate-700">
          Switch to {darkMode ? 'Light' : 'Dark'} Theme
        </button>
        <button type="button" onClick={() => { resetTour(); pushToast('Onboarding tour re-enabled', 'info'); }} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold dark:border-slate-700">
          Replay Onboarding Tour
        </button>
      </div>
    </div>
  );
}

export function AdminUsersPage() {
  const queryClient = useQueryClient();
  const { pushToast } = useAppStore();
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('Demo@1234');
  const [role, setRole] = useState<Role>('COORDINATOR');

  const { data } = useQuery({ queryKey: ['admin-users'], queryFn: () => apiFetch<Paginated<User>>('/api/v1/users') });

  const createUser = useMutation({
    mutationFn: () => apiFetch('/api/v1/users', { method: 'POST', body: JSON.stringify({ email, full_name: fullName, password, role }) }),
    onSuccess: () => {
      setEmail('');
      setFullName('');
      queryClient.invalidateQueries({ queryKey: ['admin-users'] });
      pushToast('User created', 'success');
    },
    onError: (e: Error) => pushToast(e.message, 'error'),
  });

  const updateRole = useMutation({
    mutationFn: ({ id, newRole }: { id: number; newRole: Role }) =>
      apiFetch(`/api/v1/users/${id}`, { method: 'PATCH', body: JSON.stringify({ role: newRole }) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-users'] });
      pushToast('Role updated', 'info');
    },
  });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Admin User Management</h1>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          createUser.mutate();
        }}
        className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-5"
      >
        <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Full name" className="rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
        <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="email@org.org" className="rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
        <input required type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" className="rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
        <select value={role} onChange={(e) => setRole(e.target.value as Role)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800">
          <option value="ADMIN">ADMIN</option>
          <option value="COORDINATOR">COORDINATOR</option>
          <option value="DRIVER">DRIVER</option>
          <option value="REQUESTER">REQUESTER</option>
        </select>
        <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white">
          <UserPlus className="h-4 w-4" /> Add User
        </button>
      </form>

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase dark:border-slate-800 dark:bg-slate-800/60">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Email</th>
              <th className="px-4 py-3">Role</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {(data?.items || []).map((u) => (
              <tr key={u.id}>
                <td className="px-4 py-3 font-medium">{u.full_name}</td>
                <td className="px-4 py-3 text-slate-500">{u.email}</td>
                <td className="px-4 py-3">
                  <select
                    value={u.role}
                    onChange={(e) => updateRole.mutate({ id: u.id, newRole: e.target.value as Role })}
                    className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="ADMIN">ADMIN</option>
                    <option value="COORDINATOR">COORDINATOR</option>
                    <option value="DRIVER">DRIVER</option>
                    <option value="REQUESTER">REQUESTER</option>
                  </select>
                </td>
                <td className="px-4 py-3 text-xs">{u.is_active ? 'Active' : 'Disabled'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
