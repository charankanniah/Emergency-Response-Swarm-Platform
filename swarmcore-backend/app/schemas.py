from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleType = Literal["ADMIN", "COORDINATOR", "DRIVER", "REQUESTER"]
PublicRoleType = Literal["DRIVER", "REQUESTER"]
SeverityType = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
VehicleType = Literal["truck", "van", "boat", "drone"]
VehicleStatusType = Literal["IDLE", "EN_ROUTE", "LOADING", "OFFLINE"]
RequestStatusType = Literal["PENDING", "APPROVED", "ASSIGNED", "IN_TRANSIT", "DELIVERED", "FAILED", "CANCELLED"]
OrderStatusType = Literal["PENDING", "APPROVED", "ASSIGNED", "IN_TRANSIT", "DELIVERED", "FAILED", "CANCELLED"]


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PaginatedResponse(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int


# --- Auth & Users ---
class UserOut(OrmSchema):
    id: int
    email: str
    full_name: str
    role: str
    phone: str
    is_active: bool
    created_at: datetime


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    role: PublicRoleType = "REQUESTER"
    phone: str = Field(default="", max_length=40)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class ProfileUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=40)


class AdminUserCreateIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    role: RoleType = "REQUESTER"
    phone: str = Field(default="", max_length=40)
    is_active: bool = True


class AdminUserUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: RoleType | None = None
    phone: str | None = Field(default=None, max_length=40)
    is_active: bool | None = None


# --- Zones & Alerts ---
class ZoneOut(OrmSchema):
    id: int
    name: str
    region_name: str
    center_lat: float
    center_lon: float
    radius_km: float
    hazard_score: int
    is_safe: bool
    weather_summary: str
    last_weather_json: str
    last_weather_check: datetime | None
    updated_at: datetime


class ZoneUpdateIn(BaseModel):
    hazard_score: int | None = Field(default=None, ge=0, le=100)
    is_safe: bool | None = None
    radius_km: float | None = Field(default=None, gt=0.1, le=200)


class AlertOut(OrmSchema):
    id: int
    zone_id: int | None
    title: str
    severity: str
    category: str
    message: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AlertCreateIn(BaseModel):
    zone_id: int | None = None
    title: str = Field(min_length=3, max_length=200)
    severity: SeverityType = "HIGH"
    category: str = Field(default="WEATHER", max_length=32)
    message: str = Field(min_length=3, max_length=2000)


class AlertUpdateIn(BaseModel):
    severity: SeverityType | None = None
    is_active: bool | None = None
    message: str | None = Field(default=None, max_length=2000)


# --- Vehicles ---
class VehicleOut(OrmSchema):
    id: int
    callsign: str
    vehicle_type: str
    driver_id: int | None
    capacity_kg: float
    current_load_kg: float
    lat: float
    lon: float
    speed_kmh: float
    heading: float
    status: str
    current_route_geojson: str
    route_progress: float
    last_ping: datetime
    updated_at: datetime


class VehicleCreateIn(BaseModel):
    callsign: str = Field(min_length=2, max_length=64)
    vehicle_type: VehicleType = "truck"
    driver_id: int | None = None
    capacity_kg: float = Field(gt=0, default=2000.0)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class VehicleUpdateIn(BaseModel):
    driver_id: int | None = None
    capacity_kg: float | None = Field(default=None, gt=0)
    current_load_kg: float | None = Field(default=None, ge=0)
    status: VehicleStatusType | None = None


class VehicleLocationPingIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    speed_kmh: float = Field(default=0.0, ge=0, le=300)
    heading: float = Field(default=0.0, ge=0, le=360)


# --- Warehouses & Inventory ---
class WarehouseOut(OrmSchema):
    id: int
    name: str
    code: str
    lat: float
    lon: float
    address: str
    capacity_units: int
    is_active: bool
    created_at: datetime


class WarehouseCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=24)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    address: str = Field(default="", max_length=255)
    capacity_units: int = Field(default=10000, gt=0)


class InventoryItemOut(OrmSchema):
    id: int
    warehouse_id: int
    category: str
    name: str
    quantity: float
    unit: str
    min_threshold: float
    expiry_date: str | None
    priority: int
    updated_at: datetime


class InventoryCreateIn(BaseModel):
    warehouse_id: int
    category: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    quantity: float = Field(ge=0)
    unit: str = Field(default="units", max_length=32)
    min_threshold: float = Field(default=50.0, ge=0)
    expiry_date: str | None = Field(default=None, max_length=32)
    priority: int = Field(default=2, ge=1, le=5)


class InventoryUpdateIn(BaseModel):
    quantity: float | None = Field(default=None, ge=0)
    min_threshold: float | None = Field(default=None, ge=0)
    expiry_date: str | None = Field(default=None, max_length=32)
    priority: int | None = Field(default=None, ge=1, le=5)


# --- Requests & Orders ---
class ReliefRequestOut(OrmSchema):
    id: int
    requester_id: int
    zone_id: int | None
    item_category: str
    item_name: str
    quantity: float
    unit: str
    people_affected: int
    urgency: str
    status: str
    lat: float
    lon: float
    address_label: str
    notes: str
    created_at: datetime
    updated_at: datetime


class ReliefRequestCreateIn(BaseModel):
    item_category: str = Field(min_length=2, max_length=40)
    item_name: str = Field(min_length=2, max_length=120)
    quantity: float = Field(gt=0)
    unit: str = Field(default="units", max_length=32)
    people_affected: int = Field(default=25, ge=1, le=100000)
    urgency: SeverityType = "HIGH"
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    address_label: str = Field(default="", max_length=255)
    notes: str = Field(default="", max_length=2000)


class ReliefRequestUpdateIn(BaseModel):
    status: RequestStatusType | None = None
    urgency: SeverityType | None = None
    notes: str | None = Field(default=None, max_length=2000)


class DispatchOrderItemOut(OrmSchema):
    id: int
    order_id: int
    request_id: int
    item_category: str
    item_name: str
    quantity: float
    unit: str


class RouteRecordOut(OrmSchema):
    id: int
    origin_lat: float
    origin_lon: float
    dest_lat: float
    dest_lon: float
    distance_km: float
    duration_minutes: float
    risk_score: int
    is_safe: bool
    reason: str
    geojson: str
    alternatives_json: str
    created_at: datetime


class DispatchOrderOut(OrmSchema):
    id: int
    order_code: str
    warehouse_id: int
    vehicle_id: int | None
    driver_id: int | None
    route_id: int | None
    status: str
    priority_score: float
    eta_minutes: float
    risk_score: int
    agent_reasoning: str
    failure_reason: str
    created_at: datetime
    updated_at: datetime
    items: list[DispatchOrderItemOut] = []
    route: RouteRecordOut | None = None


class OrderAssignIn(BaseModel):
    vehicle_id: int
    driver_id: int | None = None


class OrderStatusIn(BaseModel):
    status: OrderStatusType
    failure_reason: str = Field(default="", max_length=500)


# --- Routes ---
class RoutePlanIn(BaseModel):
    origin_lat: float = Field(ge=-90, le=90)
    origin_lon: float = Field(ge=-180, le=180)
    dest_lat: float = Field(ge=-90, le=90)
    dest_lon: float = Field(ge=-180, le=180)
    vehicle_type: VehicleType = "truck"


class RouteCandidateOut(BaseModel):
    index: int
    label: str
    distance_km: float
    duration_minutes: float
    risk_score: int
    is_safe: bool
    crossed_zones: list[str]
    geojson: dict[str, Any]


class RoutePlanOut(BaseModel):
    status: str  # OK | NO_SAFE_ROUTE
    recommended_index: int | None
    explanation: str
    alternatives_advice: list[str]
    routes: list[RouteCandidateOut]
    record_id: int | None = None


# --- Swarm, Agents, Notifications ---
class AgentEventOut(OrmSchema):
    id: int
    agent_name: str
    level: str
    action: str
    reasoning: str
    payload_json: str
    created_at: datetime


class AgentToggleIn(BaseModel):
    enabled: bool


class SwarmToggleIn(BaseModel):
    autonomous_mode: bool | None = None
    auto_approve: bool | None = None
    simulate_fleet: bool | None = None


class NotificationOut(OrmSchema):
    id: int
    user_id: int | None
    role_target: str | None
    title: str
    message: str
    severity: str
    is_read: bool
    link: str
    created_at: datetime
