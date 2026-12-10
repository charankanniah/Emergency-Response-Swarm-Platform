import { useEffect, useMemo } from 'react';
import L from 'leaflet';
import { Circle, MapContainer, Marker, Polyline, Popup, TileLayer, useMap, useMapEvents } from 'react-leaflet';
import type { ReliefRequest, RouteCandidate, Vehicle, Warehouse, Zone } from '../types';

function makeBadgeIcon(bg: string, label: string, ring = '#ffffff') {
  return L.divIcon({
    className: 'rg-marker',
    html: `<div style="background:${bg};color:#fff;border:2px solid ${ring};border-radius:9999px;width:28px;height:28px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:11px;box-shadow:0 2px 6px rgba(0,0,0,0.35);">${label}</div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  });
}

const VEHICLE_ICONS: Record<string, L.DivIcon> = {
  truck: makeBadgeIcon('#0284c7', 'T'),
  van: makeBadgeIcon('#2563eb', 'V'),
  boat: makeBadgeIcon('#0d9488', 'B'),
  drone: makeBadgeIcon('#7c3aed', 'D'),
  OFFLINE: makeBadgeIcon('#64748b', 'X'),
};

const WAREHOUSE_ICON = makeBadgeIcon('#0f766e', 'W', '#ccfbf1');
const REQ_CRITICAL_ICON = makeBadgeIcon('#dc2626', '!');
const REQ_NORMAL_ICON = makeBadgeIcon('#d97706', 'R');
const PICK_ICON = makeBadgeIcon('#0ea5e9', '+', '#fef08a');

function ClickSelector({ onPick }: { onPick?: (lat: number, lon: number) => void }) {
  useMapEvents({
    click(e) {
      if (onPick) {
        onPick(Number(e.latlng.lat.toFixed(5)), Number(e.latlng.lng.toFixed(5)));
      }
    },
  });
  return null;
}

function MapRecenter({ target }: { target: { lat: number; lon: number } | null }) {
  const map = useMap();
  useEffect(() => {
    if (target) {
      map.panTo([target.lat, target.lon]);
    }
  }, [map, target?.lat, target?.lon]);
  return null;
}

export interface MapBoardProps {
  zones?: Zone[];
  vehicles?: Vehicle[];
  warehouses?: Warehouse[];
  requests?: ReliefRequest[];
  routes?: RouteCandidate[];
  recommendedRouteIndex?: number | null;
  layers?: {
    vehicles?: boolean;
    warehouses?: boolean;
    requests?: boolean;
    zones?: boolean;
    routes?: boolean;
  };
  heightClass?: string;
  pickedPoint?: { lat: number; lon: number } | null;
  onPickLocation?: (lat: number, lon: number) => void;
}

export function MapBoard({
  zones = [],
  vehicles = [],
  warehouses = [],
  requests = [],
  routes = [],
  recommendedRouteIndex = null,
  layers = { vehicles: true, warehouses: true, requests: true, zones: true, routes: true },
  heightClass = 'h-96',
  pickedPoint = null,
  onPickLocation,
}: MapBoardProps) {
  const center: [number, number] = useMemo(() => {
    if (pickedPoint) return [pickedPoint.lat, pickedPoint.lon];
    if (zones.length > 0) return [zones[0].center_lat - 0.02, zones[0].center_lon - 0.02];
    if (warehouses.length > 0) return [warehouses[0].lat, warehouses[0].lon];
    return [13.0827, 80.2707];
  }, [pickedPoint, zones, warehouses]);

  return (
    <div className={`w-full overflow-hidden rounded-xl border border-slate-200 dark:border-slate-800 ${heightClass}`}>
      <MapContainer center={center} zoom={12} className="h-full w-full" scrollWheelZoom={true}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {onPickLocation && <ClickSelector onPick={onPickLocation} />}
        <MapRecenter target={pickedPoint} />

        {layers.zones !== false &&
          zones.map((z) => {
            const color = !z.is_safe || z.hazard_score >= 70 ? '#dc2626' : z.hazard_score >= 45 ? '#f59e0b' : '#10b981';
            return (
              <Circle
                key={`z-${z.id}`}
                center={[z.center_lat, z.center_lon]}
                radius={z.radius_km * 1000}
                pathOptions={{ color, fillColor: color, fillOpacity: 0.16, weight: 2 }}
              >
                <Popup>
                  <div className="text-xs">
                    <div className="font-bold">{z.name}</div>
                    <div>Hazard Score: {z.hazard_score}/100 ({z.is_safe ? 'SAFE' : 'UNSAFE'})</div>
                    <div className="text-slate-600">{z.weather_summary}</div>
                  </div>
                </Popup>
              </Circle>
            );
          })}

        {layers.warehouses !== false &&
          warehouses.map((w) => (
            <Marker key={`wh-${w.id}`} position={[w.lat, w.lon]} icon={WAREHOUSE_ICON}>
              <Popup>
                <div className="text-xs">
                  <div className="font-bold">{w.name} ({w.code})</div>
                  <div>{w.address}</div>
                </div>
              </Popup>
            </Marker>
          ))}

        {layers.requests !== false &&
          requests
            .filter((r) => r.status !== 'DELIVERED' && r.status !== 'CANCELLED')
            .map((r) => (
              <Marker
                key={`req-${r.id}`}
                position={[r.lat, r.lon]}
                icon={r.urgency === 'CRITICAL' ? REQ_CRITICAL_ICON : REQ_NORMAL_ICON}
              >
                <Popup>
                  <div className="text-xs">
                    <div className="font-bold">{r.item_name} ({r.quantity} {r.unit})</div>
                    <div>Urgency: {r.urgency} | People: {r.people_affected}</div>
                    <div>Status: {r.status}</div>
                    <div>{r.address_label}</div>
                  </div>
                </Popup>
              </Marker>
            ))}

        {layers.routes !== false &&
          vehicles
            .filter((v) => v.status === 'EN_ROUTE' && v.current_route_geojson)
            .map((v) => {
              try {
                const geo = JSON.parse(v.current_route_geojson);
                const latLngs: [number, number][] = (geo.coordinates || []).map((c: [number, number]) => [c[1], c[0]]);
                if (latLngs.length < 2) return null;
                return (
                  <Polyline
                    key={`vr-${v.id}`}
                    positions={latLngs}
                    pathOptions={{ color: '#0284c7', weight: 4, dashArray: '6 6', opacity: 0.8 }}
                  />
                );
              } catch {
                return null;
              }
            })}

        {layers.routes !== false &&
          routes.map((r) => {
            const latLngs: [number, number][] = r.geojson.coordinates.map((c) => [c[1], c[0]]);
            const isRec = recommendedRouteIndex === r.index;
            const color = !r.is_safe ? '#dc2626' : isRec ? '#16a34a' : '#64748b';
            return (
              <Polyline
                key={`plan-${r.index}`}
                positions={latLngs}
                pathOptions={{ color, weight: isRec ? 6 : 3, opacity: isRec ? 0.95 : 0.65 }}
              >
                <Popup>
                  <div className="text-xs">
                    <div className="font-bold">{r.label}</div>
                    <div>{r.distance_km} km | {r.duration_minutes} min | Risk {r.risk_score}/100</div>
                    <div>{r.is_safe ? 'Safe corridor' : 'BLOCKED (Critical zone)'}</div>
                  </div>
                </Popup>
              </Polyline>
            );
          })}

        {layers.vehicles !== false &&
          vehicles.map((v) => (
            <Marker
              key={`veh-${v.id}`}
              position={[v.lat, v.lon]}
              icon={v.status === 'OFFLINE' ? VEHICLE_ICONS.OFFLINE : VEHICLE_ICONS[v.vehicle_type] || VEHICLE_ICONS.truck}
            >
              <Popup>
                <div className="text-xs">
                  <div className="font-bold">{v.callsign} ({v.vehicle_type})</div>
                  <div>Status: {v.status} | Speed: {v.speed_kmh} km/h</div>
                  <div>Load: {v.current_load_kg}/{v.capacity_kg} kg</div>
                </div>
              </Popup>
            </Marker>
          ))}

        {pickedPoint && (
          <Marker position={[pickedPoint.lat, pickedPoint.lon]} icon={PICK_ICON}>
            <Popup>Selected Location ({pickedPoint.lat}, {pickedPoint.lon})</Popup>
          </Marker>
        )}
      </MapContainer>
    </div>
  );
}
