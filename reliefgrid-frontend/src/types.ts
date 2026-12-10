export type Role = 'ADMIN' | 'COORDINATOR' | 'DRIVER' | 'REQUESTER';
export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  phone: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Zone {
  id: number;
  name: string;
  region_name: string;
  center_lat: number;
  center_lon: number;
  radius_km: number;
  hazard_score: number;
  is_safe: boolean;
  weather_summary: string;
  last_weather_json: string;
  last_weather_check: string | null;
  updated_at: string;
}

export interface Alert {
  id: number;
  zone_id: number | null;
  title: string;
  severity: Severity;
  category: string;
  message: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Vehicle {
  id: number;
  callsign: string;
  vehicle_type: 'truck' | 'van' | 'boat' | 'drone';
  driver_id: number | null;
  capacity_kg: number;
  current_load_kg: number;
  lat: number;
  lon: number;
  speed_kmh: number;
  heading: number;
  status: 'IDLE' | 'EN_ROUTE' | 'LOADING' | 'OFFLINE';
  current_route_geojson: string;
  route_progress: number;
  last_ping: string;
  updated_at: string;
}

export interface Warehouse {
  id: number;
  name: string;
  code: string;
  lat: number;
  lon: number;
  address: string;
  capacity_units: number;
  is_active: boolean;
  created_at: string;
}

export interface InventoryItem {
  id: number;
  warehouse_id: number;
  category: string;
  name: string;
  quantity: number;
  unit: string;
  min_threshold: number;
  expiry_date: string | null;
  priority: number;
  updated_at: string;
}

export interface ReliefRequest {
  id: number;
  requester_id: number;
  zone_id: number | null;
  item_category: string;
  item_name: string;
  quantity: number;
  unit: string;
  people_affected: number;
  urgency: Severity;
  status: string;
  lat: number;
  lon: number;
  address_label: string;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface RouteRecord {
  id: number;
  origin_lat: number;
  origin_lon: number;
  dest_lat: number;
  dest_lon: number;
  distance_km: number;
  duration_minutes: number;
  risk_score: number;
  is_safe: boolean;
  reason: string;
  geojson: string;
  alternatives_json: string;
  created_at: string;
}

export interface DispatchOrderItem {
  id: number;
  order_id: number;
  request_id: number;
  item_category: string;
  item_name: string;
  quantity: number;
  unit: string;
}

export interface DispatchOrder {
  id: number;
  order_code: string;
  warehouse_id: number;
  vehicle_id: number | null;
  driver_id: number | null;
  route_id: number | null;
  status: 'PENDING' | 'APPROVED' | 'ASSIGNED' | 'IN_TRANSIT' | 'DELIVERED' | 'FAILED' | 'CANCELLED';
  priority_score: number;
  eta_minutes: number;
  risk_score: number;
  agent_reasoning: string;
  failure_reason: string;
  created_at: string;
  updated_at: string;
  items: DispatchOrderItem[];
  route: RouteRecord | null;
}

export interface RouteCandidate {
  index: number;
  label: string;
  distance_km: number;
  duration_minutes: number;
  risk_score: number;
  is_safe: boolean;
  crossed_zones: string[];
  geojson: { type: 'LineString'; coordinates: [number, number][] };
}

export interface RoutePlanResponse {
  status: 'OK' | 'NO_SAFE_ROUTE';
  recommended_index: number | null;
  explanation: string;
  alternatives_advice: string[];
  routes: RouteCandidate[];
  record_id: number | null;
}

export interface AgentSnapshot {
  name: string;
  description: string;
  status: 'idle' | 'running' | 'error';
  enabled: boolean;
  last_run: string | null;
  last_error: string | null;
  logs: string[];
}

export interface AgentEvent {
  id: number;
  agent_name: string;
  level: string;
  action: string;
  reasoning: string;
  payload_json: string;
  created_at: string;
}

export interface NotificationItem {
  id: number;
  user_id: number | null;
  role_target: string | null;
  title: string;
  message: string;
  severity: string;
  is_read: boolean;
  link: string;
  created_at: string;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface SwarmStatus {
  autonomous_mode: boolean;
  auto_approve: boolean;
  simulate_fleet: boolean;
  llm: { mode: 'ai' | 'rules'; provider: string; model: string };
  agents: AgentSnapshot[];
}
