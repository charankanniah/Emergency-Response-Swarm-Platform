import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, CheckCircle2, Compass, Crosshair, MapPin, PackagePlus, Route as RouteIcon, Search, ShieldAlert, X } from 'lucide-react';
import { apiFetch } from '../api';
import { SeverityBadge } from '../components/Layout';
import { MapBoard } from '../components/MapBoard';
import { useAppStore } from '../store';
import type {
  DispatchOrder,
  InventoryItem,
  Paginated,
  ReliefRequest,
  RoutePlanResponse,
  Severity,
  Vehicle,
  Warehouse,
  Zone,
} from '../types';

const CATEGORIES = ['water', 'food', 'medicine', 'medical kits', 'blankets', 'tents', 'fuel'];

export function InventoryPage() {
  const queryClient = useQueryClient();
  const { pushToast, searchQuery } = useAppStore();
  const [catFilter, setCatFilter] = useState('');
  const [lowOnly, setLowOnly] = useState(false);
  const [whId, setWhId] = useState(1);
  const [newCat, setNewCat] = useState('water');
  const [newName, setNewName] = useState('');
  const [newQty, setNewQty] = useState(100);
  const [newUnit, setNewUnit] = useState('units');
  const [nearLat, setNearLat] = useState(13.0827);
  const [nearLon, setNearLon] = useState(80.2707);
  const [nearCat, setNearCat] = useState('water');

  const { data: warehouses = [] } = useQuery({ queryKey: ['warehouses'], queryFn: () => apiFetch<Warehouse[]>('/api/v1/warehouses') });
  useEffect(() => {
    if (warehouses.length > 0 && !warehouses.some((w) => w.id === whId)) {
      setWhId(warehouses[0].id);
    }
  }, [warehouses, whId]);
  const { data: invPage } = useQuery({
    queryKey: ['inventory', catFilter, lowOnly],
    queryFn: () => apiFetch<Paginated<InventoryItem>>(`/api/v1/inventory?category=${encodeURIComponent(catFilter)}&low_stock_only=${lowOnly}`),
  });
  const { data: availData, refetch: searchNear } = useQuery({
    queryKey: ['inventory-near', nearLat, nearLon, nearCat],
    queryFn: () => apiFetch<{ matches: Array<{ warehouse_name: string; distance_km: number; name: string; quantity: number; unit: string }> }>(`/api/v1/inventory/availability?lat=${nearLat}&lon=${nearLon}&item=${encodeURIComponent(nearCat)}`),
    enabled: false,
  });

  const addItem = useMutation({
    mutationFn: () =>
      apiFetch('/api/v1/inventory', {
        method: 'POST',
        body: JSON.stringify({ warehouse_id: whId, category: newCat, name: newName, quantity: Number(newQty), unit: newUnit }),
      }),
    onSuccess: () => {
      setNewName('');
      queryClient.invalidateQueries({ queryKey: ['inventory'] });
      pushToast('Supply line added', 'success');
    },
    onError: (e: Error) => pushToast(e.message, 'error'),
  });

  const adjustQty = useMutation({
    mutationFn: ({ id, quantity }: { id: number; quantity: number }) =>
      apiFetch(`/api/v1/inventory/${id}`, { method: 'PATCH', body: JSON.stringify({ quantity }) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['inventory'] });
      pushToast('Inventory quantity updated', 'info');
    },
  });

  const whMap = Object.fromEntries(warehouses.map((w) => [w.id, w]));
  const items = (invPage?.items || []).filter(
    (i) => !searchQuery || i.name.toLowerCase().includes(searchQuery.toLowerCase()) || i.category.includes(searchQuery.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Warehouse Inventory</h1>
          <p className="text-sm text-slate-500">Monitor relief supplies, low-stock thresholds, and depot proximity</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium dark:border-slate-700 dark:bg-slate-900">
            <option value="">All Categories</option>
            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold dark:border-slate-700 dark:bg-slate-900">
            <input type="checkbox" checked={lowOnly} onChange={(e) => setLowOnly(e.target.checked)} className="accent-red-600" />
            Low Stock Only
          </label>
        </div>
      </div>

      {/* Add Supply Line */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          addItem.mutate();
        }}
        className="grid gap-2 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-6"
      >
        <select value={whId} onChange={(e) => setWhId(Number(e.target.value))} className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800">
          {warehouses.map((w) => <option key={w.id} value={w.id}>{w.code} — {w.name}</option>)}
        </select>
        <select value={newCat} onChange={(e) => setNewCat(e.target.value)} className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800">
          {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <input required value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Item name" className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800 sm:col-span-2" />
        <div className="flex gap-1">
          <input type="number" min={0} required value={newQty} onChange={(e) => setNewQty(Number(e.target.value))} className="w-20 rounded-lg border border-slate-300 px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-800" />
          <input value={newUnit} onChange={(e) => setNewUnit(e.target.value)} className="w-20 rounded-lg border border-slate-300 px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-800" />
        </div>
        <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-sky-600 px-3 py-2 text-xs font-semibold text-white hover:bg-sky-700">
          <PackagePlus className="h-4 w-4" /> Add Stock
        </button>
      </form>

      {/* Proximity Query */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-bold">Inventory Scout — Available Near Coordinates:</span>
          <input type="number" step="0.001" value={nearLat} onChange={(e) => setNearLat(Number(e.target.value))} className="w-24 rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-800" />
          <input type="number" step="0.001" value={nearLon} onChange={(e) => setNearLon(Number(e.target.value))} className="w-24 rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-800" />
          <select value={nearCat} onChange={(e) => setNearCat(e.target.value)} className="rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-800">
            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <button type="button" onClick={() => searchNear()} className="inline-flex items-center gap-1 rounded bg-slate-900 px-3 py-1 font-semibold text-white dark:bg-sky-600">
            <Search className="h-3.5 w-3.5" /> Scout Nearby
          </button>
        </div>
        {availData?.matches && (
          <div className="mt-3 grid gap-2 sm:grid-cols-3">
            {availData.matches.slice(0, 3).map((m, idx) => (
              <div key={idx} className="rounded-lg bg-slate-50 p-2 text-xs dark:bg-slate-800">
                <div className="font-bold">{m.warehouse_name} ({m.distance_km} km)</div>
                <div>{m.name}: {m.quantity} {m.unit}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Inventory Table */}
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase dark:border-slate-800 dark:bg-slate-800/60">
            <tr>
              <th className="px-4 py-3">Item</th>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3">Warehouse</th>
              <th className="px-4 py-3">Stock</th>
              <th className="px-4 py-3">Quick Adjust</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {items.map((item) => {
              const isLow = item.quantity <= item.min_threshold;
              return (
                <tr key={item.id} className={isLow ? 'bg-red-50/70 dark:bg-red-950/20' : ''}>
                  <td className="px-4 py-3 font-medium">
                    {item.name}
                    {isLow && <span className="ml-2 rounded bg-red-600 px-1.5 py-0.5 text-[10px] font-bold text-white">LOW STOCK</span>}
                  </td>
                  <td className="px-4 py-3 capitalize text-slate-500">{item.category}</td>
                  <td className="px-4 py-3 text-xs">{whMap[item.warehouse_id]?.code || item.warehouse_id}</td>
                  <td className="px-4 py-3 font-semibold">{item.quantity} {item.unit} <span className="text-xs font-normal text-slate-400">(min {item.min_threshold})</span></td>
                  <td className="px-4 py-3">
                    <div className="flex gap-1">
                      <button type="button" onClick={() => adjustQty.mutate({ id: item.id, quantity: item.quantity + 50 })} className="rounded border border-slate-300 px-2 py-1 text-xs font-semibold hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800">+50</button>
                      <button type="button" onClick={() => adjustQty.mutate({ id: item.id, quantity: Math.max(0, item.quantity - 25) })} className="rounded border border-slate-300 px-2 py-1 text-xs font-semibold hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800">-25</button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

const TIMELINE_STEPS = ['PENDING', 'APPROVED', 'ASSIGNED', 'IN_TRANSIT', 'DELIVERED'];

export function RequestsPage() {
  const queryClient = useQueryClient();
  const { pushToast } = useAppStore();
  const [step, setStep] = useState(1);
  const [category, setCategory] = useState('water');
  const [itemName, setItemName] = useState('Potable Water Jerrycans (20L)');
  const [quantity, setQuantity] = useState(40);
  const [unit, setUnit] = useState('cans');
  const [people, setPeople] = useState(150);
  const [urgency, setUrgency] = useState<Severity>('CRITICAL');
  const [notes, setNotes] = useState('');
  const [lat, setLat] = useState(13.078);
  const [lon, setLon] = useState(80.261);
  const [addressLabel, setAddressLabel] = useState('Civic Relief Point');

  const { data: zones = [] } = useQuery({ queryKey: ['zones'], queryFn: () => apiFetch<Zone[]>('/api/v1/zones') });
  const { data: reqPage } = useQuery({
    queryKey: ['requests'],
    queryFn: () => apiFetch<Paginated<ReliefRequest>>('/api/v1/requests'),
    refetchInterval: 10000,
  });

  const submitReq = useMutation({
    mutationFn: () =>
      apiFetch('/api/v1/requests', {
        method: 'POST',
        body: JSON.stringify({
          item_category: category,
          item_name: itemName,
          quantity: Number(quantity),
          unit,
          people_affected: Number(people),
          urgency,
          lat,
          lon,
          address_label: addressLabel,
          notes,
        }),
      }),
    onSuccess: () => {
      setStep(1);
      setNotes('');
      queryClient.invalidateQueries({ queryKey: ['requests'] });
      pushToast('Relief request submitted to swarm queue!', 'success');
    },
    onError: (e: Error) => pushToast(e.message, 'error'),
  });

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      pushToast('Geolocation unavailable; using sector center.', 'warn');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(Number(pos.coords.latitude.toFixed(5)));
        setLon(Number(pos.coords.longitude.toFixed(5)));
        setAddressLabel('Current GPS Position');
        pushToast('Captured your GPS coordinates', 'success');
      },
      () => {
        pushToast('Location permission denied; click on the map instead.', 'warn');
      }
    );
  };

  const requests = reqPage?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Relief Requests</h1>
        <p className="text-sm text-slate-500">Submit essential supply requests in 3 guided steps and track live delivery status</p>
      </div>

      {/* 3-Step Request Wizard */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-4 flex items-center gap-2 text-xs font-bold uppercase tracking-wide">
          {[1, 2, 3].map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => setStep(n)}
              className={`rounded-full px-3 py-1 ${step === n ? 'bg-sky-600 text-white' : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'}`}
            >
              Step {n}: {n === 1 ? 'Supplies' : n === 2 ? 'Urgency & People' : 'Location'}
            </button>
          ))}
        </div>

        {step === 1 && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-medium">Category</label>
              <select value={category} onChange={(e) => setCategory(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800">
                {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium">Supply Item Name</label>
              <input value={itemName} onChange={(e) => setItemName(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
            </div>
            <div>
              <label className="block text-sm font-medium">Quantity</label>
              <input type="number" min={1} value={quantity} onChange={(e) => setQuantity(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
            </div>
            <div>
              <label className="block text-sm font-medium">Unit</label>
              <input value={unit} onChange={(e) => setUnit(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
            </div>
            <div className="sm:col-span-2 flex justify-end">
              <button
                type="button"
                onClick={() => {
                  if (itemName.trim().length < 2 || quantity <= 0) {
                    pushToast('Enter a valid supply item name (2+ chars) and quantity > 0.', 'error');
                    return;
                  }
                  setStep(2);
                }}
                className="rounded-lg bg-sky-600 px-5 py-2 text-sm font-semibold text-white"
              >
                Next: People &amp; Urgency
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-medium">People Affected</label>
              <input type="number" min={1} value={people} onChange={(e) => setPeople(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
            </div>
            <div>
              <label className="block text-sm font-medium">Urgency Level</label>
              <select value={urgency} onChange={(e) => setUrgency(e.target.value as Severity)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800">
                <option value="CRITICAL">CRITICAL (Life-Safety)</option>
                <option value="HIGH">HIGH</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="LOW">LOW</option>
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="block text-sm font-medium">Field Notes / Access Info</label>
              <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Road conditions, shelter gate contact..." className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
            </div>
            <div className="sm:col-span-2 flex justify-between">
              <button type="button" onClick={() => setStep(1)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold dark:border-slate-700">Back</button>
              <button
                type="button"
                onClick={() => {
                  if (people < 1) {
                    pushToast('People affected must be at least 1.', 'error');
                    return;
                  }
                  setStep(3);
                }}
                className="rounded-lg bg-sky-600 px-5 py-2 text-sm font-semibold text-white"
              >
                Next: Location
              </button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" onClick={useMyLocation} className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500 px-3 py-2 text-xs font-semibold text-sky-600 dark:text-sky-400">
                <Crosshair className="h-4 w-4" /> Use my location
              </button>
              <input value={addressLabel} onChange={(e) => setAddressLabel(e.target.value)} placeholder="Drop-off landmark" className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800" />
              <span className="text-xs text-slate-500">Click map to move pin ({lat}, {lon})</span>
            </div>

            <MapBoard
              zones={zones}
              pickedPoint={{ lat, lon }}
              onPickLocation={(plat, plon) => {
                setLat(plat);
                setLon(plon);
              }}
              heightClass="h-64"
            />

            <div className="flex justify-between">
              <button type="button" onClick={() => setStep(2)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold dark:border-slate-700">Back</button>
              <button
                type="button"
                disabled={submitReq.isPending}
                onClick={() => submitReq.mutate()}
                className="rounded-lg bg-emerald-600 px-6 py-2.5 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                {submitReq.isPending ? 'Submitting...' : 'Submit Relief Request'}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Request List with Status Timeline */}
      <div className="space-y-3">
        <h2 className="text-lg font-bold">Submitted Requests &amp; Live Timelines</h2>
        {requests.map((r) => {
          const activeIdx = TIMELINE_STEPS.indexOf(r.status);
          return (
            <div key={r.id} className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-bold">#{r.id} — {r.item_name}</span>{' '}
                  <span className="text-sm text-slate-500">({r.quantity} {r.unit} • {r.people_affected} people)</span>
                </div>
                <div className="flex items-center gap-2">
                  <SeverityBadge severity={r.urgency} />
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-bold dark:bg-slate-800">{r.status}</span>
                </div>
              </div>
              <div className="mt-1 flex items-center gap-1 text-xs text-slate-500">
                <MapPin className="h-3.5 w-3.5" /> {r.address_label}
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-2">
                {TIMELINE_STEPS.map((st, idx) => {
                  const done = activeIdx >= idx;
                  return (
                    <div key={st} className="flex items-center gap-1.5 text-xs">
                      <span className={`inline-flex h-5 w-5 items-center justify-center rounded-full text-[10px] font-bold ${done ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-500 dark:bg-slate-800'}`}>
                        {done ? '✓' : idx + 1}
                      </span>
                      <span className={done ? 'font-semibold text-emerald-700 dark:text-emerald-400' : 'text-slate-400'}>{st}</span>
                      {idx < TIMELINE_STEPS.length - 1 && <span className="text-slate-300">→</span>}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function OrdersPage() {
  const queryClient = useQueryClient();
  const { user, pushToast } = useAppStore();
  const [selectedOrder, setSelectedOrder] = useState<DispatchOrder | null>(null);
  const [assignVehId, setAssignVehId] = useState<number>(0);

  const { data: ordPage } = useQuery({
    queryKey: ['orders'],
    queryFn: () => apiFetch<Paginated<DispatchOrder>>('/api/v1/orders'),
    refetchInterval: 10000,
  });
  const { data: vehicles = [] } = useQuery({ queryKey: ['vehicles', 'live'], queryFn: () => apiFetch<Vehicle[]>('/api/v1/vehicles/live') });

  const approveOrder = useMutation({
    mutationFn: (id: number) => apiFetch<DispatchOrder>(`/api/v1/orders/${id}/approve`, { method: 'POST' }),
    onSuccess: (updated) => {
      setSelectedOrder(updated);
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['requests'] });
      pushToast(`Order ${updated.order_code} approved!`, 'success');
    },
    onError: (e: Error) => pushToast(e.message, 'error'),
  });

  const assignOrder = useMutation({
    mutationFn: ({ id, vehicle_id }: { id: number; vehicle_id: number }) =>
      apiFetch<DispatchOrder>(`/api/v1/orders/${id}/assign`, { method: 'POST', body: JSON.stringify({ vehicle_id }) }),
    onSuccess: (updated) => {
      setSelectedOrder(updated);
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      pushToast(`Assigned vehicle to ${updated.order_code}`, 'success');
    },
  });

  const cancelOrder = useMutation({
    mutationFn: (id: number) => apiFetch<DispatchOrder>(`/api/v1/orders/${id}/cancel`, { method: 'POST' }),
    onSuccess: (updated) => {
      setSelectedOrder(updated);
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      pushToast(`Order ${updated.order_code} cancelled`, 'warn');
    },
  });

  const orders = ordPage?.items || [];
  const columns = [
    { key: 'PENDING', title: 'Pending Approval', statuses: ['PENDING'] },
    { key: 'STAGED', title: 'Approved / Assigned', statuses: ['APPROVED', 'ASSIGNED'] },
    { key: 'IN_TRANSIT', title: 'In Transit', statuses: ['IN_TRANSIT'] },
    { key: 'DONE', title: 'Delivered / Closed', statuses: ['DELIVERED', 'FAILED', 'CANCELLED'] },
  ];
  const canApprove = user?.role === 'ADMIN' || user?.role === 'COORDINATOR';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Dispatch Orders Kanban</h1>
        <p className="text-sm text-slate-500">Click any order card to inspect route, items, and agent reasoning.</p>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {columns.map((col) => {
          const colOrders = orders.filter((o) => col.statuses.includes(o.status));
          return (
            <div key={col.key} className="rounded-xl border border-slate-200 bg-slate-100/70 p-3 dark:border-slate-800 dark:bg-slate-900/60">
              <div className="mb-3 flex items-center justify-between text-xs font-bold uppercase text-slate-600 dark:text-slate-300">
                <span>{col.title}</span>
                <span className="rounded-full bg-white px-2 py-0.5 dark:bg-slate-800">{colOrders.length}</span>
              </div>
              <div className="space-y-2.5">
                {colOrders.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-slate-300 p-4 text-center text-xs text-slate-400 dark:border-slate-700">No orders</div>
                ) : (
                  colOrders.map((o) => (
                    <div
                      key={o.id}
                      onClick={() => {
                        setSelectedOrder(o);
                        setAssignVehId(o.vehicle_id || vehicles[0]?.id || 1);
                      }}
                      className="cursor-pointer rounded-xl border border-slate-200 bg-white p-3 shadow-sm transition hover:border-sky-500 dark:border-slate-800 dark:bg-slate-900"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-sm">{o.order_code}</span>
                        <span className="rounded bg-sky-100 px-2 py-0.5 text-[10px] font-bold text-sky-800 dark:bg-sky-950 dark:text-sky-200">{o.status}</span>
                      </div>
                      <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                        {o.items.map((i) => `${i.quantity} ${i.unit} ${i.item_name}`).join(', ') || 'Relief cargo'}
                      </div>
                      <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
                        <span>ETA {o.eta_minutes}m</span>
                        <span>Risk {o.risk_score}/100</span>
                      </div>
                      {canApprove && o.status === 'PENDING' && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            approveOrder.mutate(o.id);
                          }}
                          className="mt-2 w-full rounded-lg bg-emerald-600 py-1.5 text-xs font-bold text-white hover:bg-emerald-700"
                        >
                          Approve Dispatch
                        </button>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Order Detail Drawer */}
      {selectedOrder && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/50">
          <div className="h-full w-full max-w-md overflow-y-auto bg-white p-6 shadow-2xl dark:bg-slate-900">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-slate-800">
              <h2 className="text-lg font-bold">{selectedOrder.order_code} — {selectedOrder.status}</h2>
              <button type="button" onClick={() => setSelectedOrder(null)} aria-label="Close order drawer"><X className="h-5 w-5" /></button>
            </div>
            <div className="mt-4 space-y-4 text-sm">
              <div className="grid grid-cols-3 gap-2 rounded-lg bg-slate-50 p-3 text-center text-xs dark:bg-slate-800">
                <div><div className="text-slate-500">Priority</div><div className="font-bold">{selectedOrder.priority_score}</div></div>
                <div><div className="text-slate-500">ETA</div><div className="font-bold">{selectedOrder.eta_minutes} min</div></div>
                <div><div className="text-slate-500">Risk</div><div className="font-bold">{selectedOrder.risk_score}/100</div></div>
              </div>

              <div>
                <h3 className="font-bold text-xs uppercase text-slate-500">Agent Reasoning</h3>
                <p className="mt-1 rounded-lg border border-sky-200 bg-sky-50 p-3 text-xs text-slate-700 dark:border-sky-900 dark:bg-sky-950/40 dark:text-slate-300">
                  {selectedOrder.agent_reasoning}
                </p>
              </div>

              <div>
                <h3 className="font-bold text-xs uppercase text-slate-500">Cargo Items</h3>
                <ul className="mt-1 space-y-1 text-xs">
                  {selectedOrder.items.map((it) => (
                    <li key={it.id} className="rounded border border-slate-200 px-3 py-2 dark:border-slate-800">
                      {it.item_name} — <strong>{it.quantity} {it.unit}</strong>
                    </li>
                  ))}
                </ul>
              </div>

              {selectedOrder.failure_reason && (
                <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700 dark:bg-red-950 dark:text-red-200">
                  <strong>Failure Reason:</strong> {selectedOrder.failure_reason}
                </div>
              )}

              {canApprove && (
                <div className="space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800">
                  {selectedOrder.status === 'PENDING' && (
                    <button type="button" onClick={() => approveOrder.mutate(selectedOrder.id)} className="w-full rounded-lg bg-emerald-600 py-2 font-semibold text-white">
                      Approve &amp; Stage Order
                    </button>
                  )}
                  <div className="flex gap-2">
                    <select value={assignVehId} onChange={(e) => setAssignVehId(Number(e.target.value))} className="flex-1 rounded-lg border border-slate-300 px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-800">
                      {vehicles.map((v) => <option key={v.id} value={v.id}>{v.callsign} ({v.vehicle_type} - {v.status})</option>)}
                    </select>
                    <button type="button" onClick={() => assignOrder.mutate({ id: selectedOrder.id, vehicle_id: assignVehId })} className="rounded-lg bg-sky-600 px-3 py-2 text-xs font-semibold text-white">
                      Assign
                    </button>
                  </div>
                  {selectedOrder.status !== 'DELIVERED' && selectedOrder.status !== 'CANCELLED' && (
                    <button type="button" onClick={() => cancelOrder.mutate(selectedOrder.id)} className="w-full rounded-lg border border-red-300 py-2 text-xs font-semibold text-red-600 hover:bg-red-50">
                      Cancel Order
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function RoutePlannerPage() {
  const { pushToast } = useAppStore();
  const [originLat, setOriginLat] = useState(13.0847);
  const [originLon, setOriginLon] = useState(80.2627);
  const [destLat, setDestLat] = useState(13.0447);
  const [destLon, setDestLon] = useState(80.2827);
  const [vehicleType, setVehicleType] = useState<'truck' | 'van' | 'boat' | 'drone'>('truck');
  const [plan, setPlan] = useState<RoutePlanResponse | null>(null);

  const { data: zones = [] } = useQuery({ queryKey: ['zones'], queryFn: () => apiFetch<Zone[]>('/api/v1/zones') });
  const { data: warehouses = [] } = useQuery({ queryKey: ['warehouses'], queryFn: () => apiFetch<Warehouse[]>('/api/v1/warehouses') });

  const runPlan = useMutation({
    mutationFn: (override?: { olat: number; olon: number; dlat: number; dlon: number; vtype: 'truck' | 'van' | 'boat' | 'drone' }) =>
      apiFetch<RoutePlanResponse>('/api/v1/routes/plan', {
        method: 'POST',
        body: JSON.stringify({
          origin_lat: override?.olat ?? originLat,
          origin_lon: override?.olon ?? originLon,
          dest_lat: override?.dlat ?? destLat,
          dest_lon: override?.dlon ?? destLon,
          vehicle_type: override?.vtype ?? vehicleType,
        }),
      }),
    onSuccess: (data) => {
      setPlan(data);
      pushToast(data.status === 'OK' ? 'Safe route computed' : 'All corridors cross CRITICAL zone', data.status === 'OK' ? 'success' : 'warn');
    },
    onError: (e: Error) => pushToast(e.message, 'error'),
  });

  const critZone = zones.find((z) => !z.is_safe) || zones[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Safe Route Planner</h1>
          <p className="text-sm text-slate-500">Evaluates OSRM candidate routes against disaster hazard zones</p>
        </div>
        {critZone && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => {
                const olat = Number((critZone.center_lat - 0.012).toFixed(5));
                const olon = Number((critZone.center_lon - 0.012).toFixed(5));
                const dlat = Number((critZone.center_lat + 0.012).toFixed(5));
                const dlon = Number((critZone.center_lon + 0.012).toFixed(5));
                setOriginLat(olat); setOriginLon(olon); setDestLat(dlat); setDestLon(dlon); setVehicleType('truck');
                runPlan.mutate({ olat, olon, dlat, dlon, vtype: 'truck' });
              }}
              className="rounded-lg border border-red-400 bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100 dark:bg-red-950 dark:text-red-200"
            >
              Test CRITICAL Zone Corridor
            </button>
            <button
              type="button"
              onClick={() => {
                const olat = 13.0967; const olon = 80.2087; const dlat = 13.0447; const dlon = 80.2457;
                setOriginLat(olat); setOriginLon(olon); setDestLat(dlat); setDestLon(dlon); setVehicleType('truck');
                runPlan.mutate({ olat, olon, dlat, dlon, vtype: 'truck' });
              }}
              className="rounded-lg border border-emerald-400 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-100 dark:bg-emerald-950 dark:text-emerald-200"
            >
              Test Safe Bypass Corridor
            </button>
          </div>
        )}
      </div>

      <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-6">
        <div>
          <label className="text-xs font-semibold">Origin Lat</label>
          <input type="number" step="0.0001" value={originLat} onChange={(e) => setOriginLat(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800" />
        </div>
        <div>
          <label className="text-xs font-semibold">Origin Lon</label>
          <input type="number" step="0.0001" value={originLon} onChange={(e) => setOriginLon(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800" />
        </div>
        <div>
          <label className="text-xs font-semibold">Dest Lat</label>
          <input type="number" step="0.0001" value={destLat} onChange={(e) => setDestLat(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800" />
        </div>
        <div>
          <label className="text-xs font-semibold">Dest Lon</label>
          <input type="number" step="0.0001" value={destLon} onChange={(e) => setDestLon(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800" />
        </div>
        <div>
          <label className="text-xs font-semibold">Vehicle Type</label>
          <select value={vehicleType} onChange={(e) => setVehicleType(e.target.value as 'truck' | 'van' | 'boat' | 'drone')} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800">
            <option value="truck">Truck</option>
            <option value="van">Van</option>
            <option value="boat">Boat</option>
            <option value="drone">Drone</option>
          </select>
        </div>
        <div className="flex items-end">
          <button type="button" disabled={runPlan.isPending} onClick={() => runPlan.mutate(undefined)} className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-sky-600 py-2 text-sm font-semibold text-white hover:bg-sky-700">
            <RouteIcon className="h-4 w-4" /> Plan Routes
          </button>
        </div>
      </div>

      {plan && (
        <div className={`rounded-xl border p-4 ${plan.status === 'OK' ? 'border-emerald-300 bg-emerald-50 dark:border-emerald-800 dark:bg-emerald-950/30' : 'border-red-300 bg-red-50 dark:border-red-800 dark:bg-red-950/30'}`}>
          <div className="flex items-center gap-2 font-bold">
            {plan.status === 'OK' ? <CheckCircle2 className="h-5 w-5 text-emerald-600" /> : <ShieldAlert className="h-5 w-5 text-red-600" />}
            <span>{plan.status === 'OK' ? 'Recommended Safe Corridor Found' : 'NO SAFE ROUTE — Dispatch Blocked'}</span>
          </div>
          <p className="mt-1 text-sm">{plan.explanation}</p>
          {plan.alternatives_advice.length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-xs space-y-0.5">
              {plan.alternatives_advice.map((adv, idx) => <li key={idx}>{adv}</li>)}
            </ul>
          )}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <MapBoard
            zones={zones}
            warehouses={warehouses}
            routes={plan?.routes || []}
            recommendedRouteIndex={plan?.recommended_index ?? null}
            heightClass="h-96"
          />
        </div>
        <div className="space-y-3">
          <h2 className="font-bold">Candidate Routes ({plan?.routes.length || 0})</h2>
          {!plan ? (
            <div className="rounded-xl border border-dashed border-slate-300 p-6 text-center text-xs text-slate-500">
              Click &quot;Plan Routes&quot; or a test preset to compare candidate corridors.
            </div>
          ) : (
            plan.routes.map((r) => {
              const isRec = plan.recommended_index === r.index;
              return (
                <div key={r.index} className={`rounded-xl border p-3 text-xs ${isRec ? 'border-emerald-500 bg-emerald-50/60 dark:bg-emerald-950/20' : !r.is_safe ? 'border-red-300 bg-red-50/60 dark:bg-red-950/20' : 'border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900'}`}>
                  <div className="flex items-center justify-between font-bold">
                    <span>{r.label}</span>
                    {isRec ? (
                      <span className="rounded bg-emerald-600 px-2 py-0.5 text-[10px] text-white">RECOMMENDED</span>
                    ) : !r.is_safe ? (
                      <span className="rounded bg-red-600 px-2 py-0.5 text-[10px] text-white">BLOCKED</span>
                    ) : (
                      <span className="rounded bg-slate-200 px-2 py-0.5 text-[10px] dark:bg-slate-700">ALTERNATIVE</span>
                    )}
                  </div>
                  <div className="mt-1.5 flex justify-between text-slate-600 dark:text-slate-300">
                    <span>{r.distance_km} km</span>
                    <span>ETA {r.duration_minutes} min</span>
                    <span>Risk {r.risk_score}/100</span>
                  </div>
                  {r.crossed_zones.length > 0 && (
                    <div className="mt-1 flex items-center gap-1 text-[11px] text-amber-700 dark:text-amber-300">
                      <AlertCircle className="h-3.5 w-3.5" /> Crosses: {r.crossed_zones.join(', ')}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
