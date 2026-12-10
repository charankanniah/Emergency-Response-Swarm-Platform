import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertOctagon, Bot, CheckCircle2, MapPin, Navigation, Play, Radio, Truck } from 'lucide-react';
import { apiFetch } from '../api';
import { useAppStore } from '../store';
import type { AgentEvent, DispatchOrder, Paginated, SwarmStatus, Vehicle } from '../types';

export function FleetPage() {
  const overrides = useAppStore((s) => s.liveVehicleOverrides);
  const { pushToast } = useAppStore();
  const queryClient = useQueryClient();

  const { data: rawVehicles = [], dataUpdatedAt } = useQuery({
    queryKey: ['vehicles', 'live'],
    queryFn: () => apiFetch<Vehicle[]>('/api/v1/vehicles/live'),
    refetchInterval: 10000,
  });

  const pingVehicle = useMutation({
    mutationFn: (v: Vehicle) =>
      apiFetch(`/api/v1/vehicles/${v.id}/location`, {
        method: 'POST',
        body: JSON.stringify({ lat: v.lat, lon: v.lon, speed_kmh: v.speed_kmh || 20, heading: v.heading }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['vehicles'] });
      pushToast('Manual GPS ping recorded', 'info');
    },
  });

  const vehicles = rawVehicles.map((v) => {
    const ov = overrides[v.id];
    if (!ov || ov._sseTs <= dataUpdatedAt) return v;
    const { _sseTs: _ignored, ...patch } = ov;
    return { ...v, ...patch };
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Fleet Telemetry &amp; Assets</h1>
        <p className="text-sm text-slate-500">Trucks, vans, rescue boats, and cargo drones tracked live</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {vehicles.map((v) => {
          const pct = Math.min(100, Math.round((v.current_load_kg / Math.max(1, v.capacity_kg)) * 100));
          return (
            <div key={v.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-bold">
                  <Truck className="h-4 w-4 text-sky-500" />
                  <span>{v.callsign}</span>
                </div>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                    v.status === 'EN_ROUTE'
                      ? 'bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-200'
                      : v.status === 'OFFLINE'
                      ? 'bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-200'
                      : 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300'
                  }`}
                >
                  {v.status}
                </span>
              </div>
              <div className="mt-1 text-xs capitalize text-slate-500">Type: {v.vehicle_type} • Speed: {v.speed_kmh} km/h</div>
              <div className="mt-3">
                <div className="flex justify-between text-xs">
                  <span>Payload</span>
                  <span>{v.current_load_kg}/{v.capacity_kg} kg ({pct}%)</span>
                </div>
                <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                  <div className="h-full bg-sky-600" style={{ width: `${pct}%` }} />
                </div>
              </div>
              <div className="mt-3 text-[11px] text-slate-500">
                <div>Pos: {v.lat.toFixed(4)}, {v.lon.toFixed(4)}</div>
                <div>Last ping: {new Date(v.last_ping).toLocaleTimeString()}</div>
              </div>
              <button
                type="button"
                onClick={() => pingVehicle.mutate(v)}
                className="mt-3 w-full rounded-lg border border-slate-300 py-1.5 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                Send Heartbeat Ping
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function DriverViewPage() {
  const queryClient = useQueryClient();
  const { user, pushToast } = useAppStore();
  const [arrivedLocal, setArrivedLocal] = useState(false);
  const [problemNote, setProblemNote] = useState('');
  const [showProblemForm, setShowProblemForm] = useState(false);
  const [lastGpsPing, setLastGpsPing] = useState<string>('Pending...');

  const { data: ordPage } = useQuery({
    queryKey: ['orders', 'driver'],
    queryFn: () => apiFetch<Paginated<DispatchOrder>>('/api/v1/orders?driver_only=true'),
    refetchInterval: 8000,
  });

  const { data: vehicles = [] } = useQuery({ queryKey: ['vehicles', 'live'], queryFn: () => apiFetch<Vehicle[]>('/api/v1/vehicles/live') });

  const orders = ordPage?.items || [];
  const activeOrder =
    orders.find((o) => o.status === 'IN_TRANSIT') ||
    orders.find((o) => o.status === 'ASSIGNED') ||
    orders.find((o) => o.status === 'APPROVED') ||
    orders[0] ||
    null;

  const myVehicle =
    (activeOrder?.vehicle_id && vehicles.find((v) => v.id === activeOrder.vehicle_id)) ||
    vehicles.find((v) => v.driver_id === user?.id) ||
    vehicles[0];

  const latestVehicleRef = useRef<Vehicle | undefined>(myVehicle);
  const latestOrderRef = useRef<DispatchOrder | null>(activeOrder);
  latestVehicleRef.current = myVehicle;
  latestOrderRef.current = activeOrder;

  const sendPing = async (lat: number, lon: number) => {
    const veh = latestVehicleRef.current;
    if (!veh) return;
    const speed = latestOrderRef.current?.status === 'IN_TRANSIT' ? 35 : 0;
    try {
      await apiFetch(`/api/v1/vehicles/${veh.id}/location`, {
        method: 'POST',
        body: JSON.stringify({ lat, lon, speed_kmh: speed, heading: veh.heading || 90 }),
      });
      setLastGpsPing(new Date().toLocaleTimeString());
    } catch {
      // silent background retry
    }
  };

  // Automatic 15-second GPS ping via browser Geolocation API
  useEffect(() => {
    if (!myVehicle?.id) return;
    const triggerPing = () => {
      const currentVeh = latestVehicleRef.current;
      if (!currentVeh) return;
      const fallbackPing = () => {
        // Avoid overwriting simulator-driven EN_ROUTE coordinates when browser geolocation is unavailable
        if (currentVeh.status !== 'EN_ROUTE') {
          void sendPing(currentVeh.lat, currentVeh.lon);
        }
      };
      if (navigator.geolocation) {
        navigator.geolocation.getCurrentPosition(
          (pos) => void sendPing(pos.coords.latitude, pos.coords.longitude),
          fallbackPing,
          { timeout: 4000 }
        );
      } else {
        fallbackPing();
      }
    };
    triggerPing();
    const timer = setInterval(triggerPing, 15000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [myVehicle?.id]);

  const updateOrderStatus = useMutation({
    mutationFn: ({ id, status, failure_reason }: { id: number; status: string; failure_reason?: string }) =>
      apiFetch<DispatchOrder>(`/api/v1/orders/${id}/status`, {
        method: 'POST',
        body: JSON.stringify({ status, failure_reason: failure_reason || '' }),
      }),
    onSuccess: (updated) => {
      setArrivedLocal(false);
      setShowProblemForm(false);
      setProblemNote('');
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['requests'] });
      queryClient.invalidateQueries({ queryKey: ['vehicles'] });
      pushToast(`Trip ${updated.order_code} marked ${updated.status}`, 'success');
    },
    onError: (e: Error) => pushToast(e.message, 'error'),
  });

  const checklist = [
    { label: 'Load verified at depot', done: !!activeOrder },
    { label: 'Trip started (EN_ROUTE)', done: activeOrder?.status === 'IN_TRANSIT' || activeOrder?.status === 'DELIVERED' },
    { label: 'Arrived at drop-off zone', done: arrivedLocal || activeOrder?.status === 'DELIVERED' },
    { label: 'Handover confirmed (DELIVERED)', done: activeOrder?.status === 'DELIVERED' },
  ];

  return (
    <div className="mx-auto max-w-lg space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Driver Console</h1>
          <p className="text-xs text-slate-500">Vehicle: {myVehicle?.callsign || 'Unassigned'} • GPS Ping: {lastGpsPing}</p>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
          <Radio className="h-3.5 w-3.5" /> 15s GPS
        </span>
      </div>

      {!activeOrder ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center dark:border-slate-800 dark:bg-slate-900">
          <Navigation className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-2 font-semibold">No active dispatch assignment right now.</p>
          <p className="mt-1 text-xs text-slate-500">Stand by for Coordinator approval or swarm dispatch.</p>
        </div>
      ) : (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-md dark:border-slate-800 dark:bg-slate-900 space-y-4">
          <div className="flex items-center justify-between">
            <span className="text-lg font-extrabold text-sky-600 dark:text-sky-400">{activeOrder.order_code}</span>
            <span className="rounded-full bg-sky-100 px-3 py-1 text-xs font-bold text-sky-800 dark:bg-sky-950 dark:text-sky-200">{activeOrder.status}</span>
          </div>

          <div className="rounded-xl bg-slate-50 p-3 text-sm dark:bg-slate-800">
            <div className="font-semibold">Cargo Manifest</div>
            <ul className="mt-1 space-y-1 text-xs text-slate-600 dark:text-slate-300">
              {activeOrder.items.map((it) => (
                <li key={it.id}>• {it.quantity} {it.unit} — {it.item_name}</li>
              ))}
            </ul>
            <div className="mt-2 flex items-center gap-2 text-xs text-slate-500">
              <MapPin className="h-3.5 w-3.5" /> ETA {activeOrder.eta_minutes} min • Risk {activeOrder.risk_score}/100
            </div>
          </div>

          {/* Step Checklist */}
          <div className="space-y-2">
            {checklist.map((c, idx) => (
              <div key={idx} className="flex items-center gap-2 text-sm">
                <span className={`flex h-5 w-5 items-center justify-center rounded-full text-xs font-bold ${c.done ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-500 dark:bg-slate-700'}`}>
                  {c.done ? '✓' : idx + 1}
                </span>
                <span className={c.done ? 'font-semibold' : 'text-slate-500'}>{c.label}</span>
              </div>
            ))}
          </div>

          {/* Big Mobile Action Buttons */}
          <div className="grid gap-3 pt-2">
            {(activeOrder.status === 'ASSIGNED' || activeOrder.status === 'APPROVED') && (
              <button
                type="button"
                onClick={() => updateOrderStatus.mutate({ id: activeOrder.id, status: 'IN_TRANSIT' })}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-sky-600 py-4 text-base font-bold text-white shadow hover:bg-sky-700"
              >
                <Play className="h-5 w-5" /> Start Trip
              </button>
            )}

            {activeOrder.status === 'IN_TRANSIT' && !arrivedLocal && (
              <button
                type="button"
                onClick={() => {
                  setArrivedLocal(true);
                  pushToast('Marked arrived at drop-off zone', 'info');
                }}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-amber-500 py-4 text-base font-bold text-slate-950 shadow hover:bg-amber-400"
              >
                <MapPin className="h-5 w-5" /> Arrived at Drop-off
              </button>
            )}

            {(activeOrder.status === 'IN_TRANSIT' || activeOrder.status === 'ASSIGNED') && (
              <button
                type="button"
                onClick={() => updateOrderStatus.mutate({ id: activeOrder.id, status: 'DELIVERED' })}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 py-4 text-base font-bold text-white shadow hover:bg-emerald-700"
              >
                <CheckCircle2 className="h-5 w-5" /> Mark Delivered
              </button>
            )}

            {activeOrder.status !== 'DELIVERED' && activeOrder.status !== 'FAILED' && (
              <button
                type="button"
                onClick={() => setShowProblemForm((s) => !s)}
                className="flex w-full items-center justify-center gap-2 rounded-xl border-2 border-red-500 py-3 text-sm font-bold text-red-600 hover:bg-red-50 dark:hover:bg-red-950"
              >
                <AlertOctagon className="h-5 w-5" /> Report Problem
              </button>
            )}
          </div>

          {showProblemForm && (
            <div className="space-y-2 rounded-xl border border-red-300 bg-red-50 p-3 dark:border-red-800 dark:bg-red-950/40">
              <input
                value={problemNote}
                onChange={(e) => setProblemNote(e.target.value)}
                placeholder="Describe blocked road / flood / vehicle issue..."
                className="w-full rounded-lg border border-red-300 px-3 py-2 text-sm dark:border-red-800 dark:bg-slate-900"
              />
              <button
                type="button"
                onClick={() => updateOrderStatus.mutate({ id: activeOrder.id, status: 'FAILED', failure_reason: problemNote || 'Driver reported blockage' })}
                className="w-full rounded-lg bg-red-600 py-2 text-sm font-bold text-white"
              >
                Confirm Delivery Exception
              </button>
            </div>
          )}
        </div>
      )}

      {orders.length > 1 && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-2 text-sm font-bold">Other Queue Assignments</h2>
          <div className="space-y-2">
            {orders.map((o) => (
              <div key={o.id} className="flex items-center justify-between text-xs">
                <span className="font-semibold">{o.order_code}</span>
                <span className="rounded bg-slate-100 px-2 py-0.5 dark:bg-slate-800">{o.status}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function AgentsPage() {
  const queryClient = useQueryClient();
  const { pushToast } = useAppStore();
  const { data: swarmStatus } = useQuery({
    queryKey: ['swarm-status'],
    queryFn: () => apiFetch<SwarmStatus>('/api/v1/swarm/status'),
    refetchInterval: 8000,
  });
  const { data: eventsPage } = useQuery({
    queryKey: ['swarm-events'],
    queryFn: () => apiFetch<Paginated<AgentEvent>>('/api/v1/swarm/events?page_size=25'),
    refetchInterval: 8000,
  });

  const toggleAgent = useMutation({
    mutationFn: ({ name, enabled }: { name: string; enabled: boolean }) =>
      apiFetch(`/api/v1/swarm/agents/${name}/toggle`, { method: 'POST', body: JSON.stringify({ enabled }) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['swarm-status'] });
      pushToast('Agent state updated', 'info');
    },
  });

  const runCycle = useMutation({
    mutationFn: () => apiFetch('/api/v1/swarm/run-cycle', { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['swarm-status'] });
      queryClient.invalidateQueries({ queryKey: ['swarm-events'] });
      pushToast('Swarm cycle executed', 'success');
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Swarm Agents Console</h1>
          <p className="text-sm text-slate-500">
            Operating in <strong>{swarmStatus?.llm?.mode === 'ai' ? 'AI mode' : 'Rules mode'}</strong> ({swarmStatus?.llm?.model || 'deterministic-rules-v1'})
          </p>
        </div>
        <button type="button" onClick={() => runCycle.mutate()} className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white">
          <Play className="h-4 w-4" /> Run Cycle Now
        </button>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {(swarmStatus?.agents || []).map((ag) => (
          <div key={ag.name} className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 font-bold">
                <Bot className="h-4 w-4 text-sky-500" />
                <span>{ag.name}</span>
              </div>
              <button
                type="button"
                onClick={() => toggleAgent.mutate({ name: ag.name, enabled: !ag.enabled })}
                className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${ag.enabled ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200' : 'bg-slate-200 text-slate-600 dark:bg-slate-800'}`}
              >
                {ag.enabled ? 'Enabled' : 'Paused'}
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-500">{ag.description}</p>
            <div className="mt-2 flex justify-between text-[11px] text-slate-400">
              <span>Status: {ag.status}</span>
              <span>Last run: {ag.last_run ? new Date(ag.last_run).toLocaleTimeString() : 'Never'}</span>
            </div>
            <div className="mt-3 max-h-24 space-y-1 overflow-y-auto rounded-lg bg-slate-50 p-2 font-mono text-[10px] text-slate-600 dark:bg-slate-950 dark:text-slate-400">
              {ag.logs.length === 0 ? 'Awaiting first execution...' : ag.logs.map((l, i) => <div key={i}>{l}</div>)}
            </div>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 font-bold">Explainable Agent Events Log</h2>
        <div className="space-y-2">
          {(eventsPage?.items || []).map((ev) => (
            <div key={ev.id} className="rounded-lg border border-slate-200 p-2.5 text-xs dark:border-slate-800">
              <div className="flex justify-between font-semibold">
                <span className="text-sky-600 dark:text-sky-400">{ev.agent_name} — {ev.action}</span>
                <span className="text-slate-400">{new Date(ev.created_at).toLocaleString()}</span>
              </div>
              <p className="mt-1 text-slate-600 dark:text-slate-300">{ev.reasoning}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
