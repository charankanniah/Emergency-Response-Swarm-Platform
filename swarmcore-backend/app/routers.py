import asyncio
from datetime import datetime, timedelta, timezone
import json
import logging
import secrets
from typing import Any
from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.agents import broadcaster, orchestrator, record_agent_event
from app.auth import (
    AppError,
    create_token,
    decode_token,
    get_current_user,
    hash_password,
    rate_limit_auth,
    require_roles,
    verify_password,
)
from app.config import get_settings
from app.database import get_db
from app.models import (
    AgentEvent,
    Alert,
    DispatchOrder,
    InventoryItem,
    Notification,
    ReliefRequest,
    RouteRecord,
    User,
    Vehicle,
    VehicleLocationHistory,
    Warehouse,
    Zone,
)
from app.schemas import (
    AdminUserCreateIn,
    AdminUserUpdateIn,
    AgentEventOut,
    AgentToggleIn,
    AlertCreateIn,
    AlertOut,
    AlertUpdateIn,
    DispatchOrderOut,
    ForgotPasswordIn,
    InventoryCreateIn,
    InventoryItemOut,
    InventoryUpdateIn,
    LoginIn,
    NotificationOut,
    OrderAssignIn,
    OrderStatusIn,
    PaginatedResponse,
    ProfileUpdateIn,
    RefreshIn,
    RegisterIn,
    ReliefRequestCreateIn,
    ReliefRequestOut,
    ReliefRequestUpdateIn,
    ResetPasswordIn,
    RoutePlanIn,
    RoutePlanOut,
    SwarmToggleIn,
    TokenOut,
    UserOut,
    VehicleCreateIn,
    VehicleLocationPingIn,
    VehicleOut,
    VehicleUpdateIn,
    WarehouseCreateIn,
    WarehouseOut,
    ZoneOut,
    ZoneUpdateIn,
)
from app.services.external import geocode_nominatim, haversine_km
from app.services.llm import llm_service

logger = logging.getLogger("swarmcore.api")
settings = get_settings()

router = APIRouter(prefix="/api/v1")


def _paginate(db: Session, stmt, schema_cls, page: int, page_size: int) -> PaginatedResponse:
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return PaginatedResponse(
        items=[schema_cls.model_validate(r).model_dump() for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


# ==================== HEALTH ====================
@router.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(select(1))
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "llm": llm_service.get_status(),
        "simulate_fleet": settings.SIMULATE_FLEET,
        "autonomous_mode": orchestrator.autonomous_mode,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ==================== AUTH ====================
@router.post("/auth/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED, tags=["Auth"])
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    rate_limit_auth(request)
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise AppError("EMAIL_EXISTS", "An account with this email already exists.", 409)
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,  # Public registration strictly DRIVER | REQUESTER
        phone=payload.phone.strip(),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenOut(
        access_token=create_token(user, "access"),
        refresh_token=create_token(user, "refresh"),
        expires_in=settings.ACCESS_TOKEN_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/auth/login", response_model=TokenOut, tags=["Auth"])
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    rate_limit_auth(request)
    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Incorrect email or password.", 401)
    if not user.is_active:
        raise AppError("ACCOUNT_DISABLED", "This account has been deactivated by an administrator.", 403)
    return TokenOut(
        access_token=create_token(user, "access"),
        refresh_token=create_token(user, "refresh"),
        expires_in=settings.ACCESS_TOKEN_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/auth/refresh", response_model=TokenOut, tags=["Auth"])
def refresh_token(payload: RefreshIn, db: Session = Depends(get_db)) -> TokenOut:
    data = decode_token(payload.refresh_token, expected_type="refresh")
    user = db.get(User, int(data["sub"]))
    if not user or not user.is_active:
        raise AppError("UNAUTHORIZED", "User account is inactive or missing.", 401)
    return TokenOut(
        access_token=create_token(user, "access"),
        refresh_token=create_token(user, "refresh"),
        expires_in=settings.ACCESS_TOKEN_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/auth/forgot-password", tags=["Auth"])
def forgot_password(payload: ForgotPasswordIn, request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    rate_limit_auth(request)
    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if user:
        token = secrets.token_urlsafe(24)
        user.reset_token = token
        user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        db.commit()
        reset_link = f"{settings.primary_frontend_url}/forgot-password?token={token}"
        logger.info("DEV PASSWORD RESET LINK for %s: %s", email, reset_link)
    return {"message": "If an account exists for that email, a password reset link has been generated (check server logs in dev)."}


@router.post("/auth/reset-password", tags=["Auth"])
def reset_password(payload: ResetPasswordIn, request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    rate_limit_auth(request)
    user = db.scalar(select(User).where(User.reset_token == payload.token))
    now = datetime.now(timezone.utc)
    if not user or not user.reset_token_expires_at:
        raise AppError("INVALID_RESET_TOKEN", "Reset token is invalid or expired.", 400)
    exp = user.reset_token_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise AppError("INVALID_RESET_TOKEN", "Reset token has expired.", 400)
    user.password_hash = hash_password(payload.new_password)
    user.reset_token = None
    user.reset_token_expires_at = None
    db.commit()
    return {"message": "Password updated successfully. You can now sign in."}


@router.get("/auth/me", response_model=UserOut, tags=["Auth"])
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)


@router.patch("/auth/me", response_model=UserOut, tags=["Auth"])
def update_me(payload: ProfileUpdateIn, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserOut:
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone.strip()
    db.commit()
    db.refresh(current_user)
    return UserOut.model_validate(current_user)


# ==================== USERS (ADMIN) ====================
@router.get("/users", response_model=PaginatedResponse, tags=["Users"])
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    role: str | None = None,
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    stmt = select(User).order_by(User.id.asc())
    if role:
        stmt = stmt.where(User.role == role)
    return _paginate(db, stmt, UserOut, page, page_size)


@router.post("/users", response_model=UserOut, status_code=201, tags=["Users"])
def admin_create_user(
    payload: AdminUserCreateIn,
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> UserOut:
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise AppError("EMAIL_EXISTS", "Email already registered.", 409)
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        phone=payload.phone.strip(),
        is_active=payload.is_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserOut, tags=["Users"])
def admin_update_user(
    user_id: int,
    payload: AdminUserUpdateIn,
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> UserOut:
    user = db.get(User, user_id)
    if not user:
        raise AppError("NOT_FOUND", "User not found.", 404)
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.role is not None:
        user.role = payload.role
    if payload.phone is not None:
        user.phone = payload.phone.strip()
    if payload.is_active is not None:
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.delete("/users/{user_id}", tags=["Users"])
def admin_delete_user(
    user_id: int,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if user_id == admin.id:
        raise AppError("CANNOT_DELETE_SELF", "You cannot delete your own admin account.", 400)
    user = db.get(User, user_id)
    if not user:
        raise AppError("NOT_FOUND", "User not found.", 404)
    db.delete(user)
    db.commit()
    return {"message": "User deleted."}


# ==================== ZONES, WEATHER & ALERTS ====================
@router.get("/zones", response_model=list[ZoneOut], tags=["Zones & Weather"])
def list_zones(_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[ZoneOut]:
    zones = db.scalars(select(Zone).order_by(Zone.id.asc())).all()
    return [ZoneOut.model_validate(z) for z in zones]


@router.patch("/zones/{zone_id}", response_model=ZoneOut, tags=["Zones & Weather"])
def update_zone(
    zone_id: int,
    payload: ZoneUpdateIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> ZoneOut:
    zone = db.get(Zone, zone_id)
    if not zone:
        raise AppError("NOT_FOUND", "Zone not found.", 404)
    if payload.hazard_score is not None:
        zone.hazard_score = payload.hazard_score
    if payload.is_safe is not None:
        zone.is_safe = payload.is_safe
    if payload.radius_km is not None:
        zone.radius_km = payload.radius_km
    db.commit()
    db.refresh(zone)
    return ZoneOut.model_validate(zone)


@router.get("/weather/zones", tags=["Zones & Weather"])
def get_weather_zones(_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    zones = db.scalars(select(Zone).order_by(Zone.id.asc())).all()
    out = []
    for z in zones:
        try:
            wx = json.loads(z.last_weather_json or "{}")
        except Exception:
            wx = {}
        out.append({
            "zone_id": z.id,
            "name": z.name,
            "hazard_score": z.hazard_score,
            "is_safe": z.is_safe,
            "weather_summary": z.weather_summary,
            "telemetry": wx,
            "last_weather_check": z.last_weather_check,
        })
    return out


@router.post("/weather/refresh", tags=["Zones & Weather"])
def refresh_weather(
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = orchestrator.weather_sentinel.run(db)
    db.commit()
    return res


@router.get("/alerts", response_model=PaginatedResponse, tags=["Alerts"])
def list_alerts(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    active_only: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    stmt = select(Alert).order_by(desc(Alert.is_active), desc(Alert.created_at))
    if active_only:
        stmt = stmt.where(Alert.is_active == True)  # noqa: E712
    return _paginate(db, stmt, AlertOut, page, page_size)


@router.post("/alerts", response_model=AlertOut, status_code=201, tags=["Alerts"])
def create_alert(
    payload: AlertCreateIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> AlertOut:
    al = Alert(
        zone_id=payload.zone_id,
        title=payload.title.strip(),
        severity=payload.severity,
        category=payload.category.upper(),
        message=payload.message.strip(),
        is_active=True,
    )
    db.add(al)
    if payload.zone_id and payload.severity == "CRITICAL":
        zone = db.get(Zone, payload.zone_id)
        if zone:
            zone.is_safe = False
            zone.hazard_score = max(zone.hazard_score, 85)
    db.flush()
    record_agent_event(db, "Orchestrator", "Manual alert created", f"{al.severity}: {al.title}", "WARN")
    db.commit()
    db.refresh(al)
    broadcaster.publish("alert_update", {"id": al.id, "title": al.title, "severity": al.severity})
    return AlertOut.model_validate(al)


@router.patch("/alerts/{alert_id}", response_model=AlertOut, tags=["Alerts"])
def update_alert(
    alert_id: int,
    payload: AlertUpdateIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> AlertOut:
    al = db.get(Alert, alert_id)
    if not al:
        raise AppError("NOT_FOUND", "Alert not found.", 404)
    if payload.severity is not None:
        al.severity = payload.severity
    if payload.is_active is not None:
        al.is_active = payload.is_active
        if not payload.is_active and al.zone_id and al.severity == "CRITICAL":
            zone = db.get(Zone, al.zone_id)
            if zone:
                other_crit = db.scalar(
                    select(Alert).where(
                        Alert.zone_id == al.zone_id,
                        Alert.id != al.id,
                        Alert.is_active == True,  # noqa: E712
                        Alert.severity == "CRITICAL",
                    )
                )
                if not other_crit:
                    zone.is_safe = True
                    zone.hazard_score = min(zone.hazard_score, 40)
    if payload.message is not None:
        al.message = payload.message.strip()
    db.commit()
    db.refresh(al)
    broadcaster.publish("alert_update", {"id": al.id, "is_active": al.is_active})
    return AlertOut.model_validate(al)


# ==================== VEHICLES ====================
@router.get("/vehicles", response_model=PaginatedResponse, tags=["Vehicles"])
def list_vehicles(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    stmt = select(Vehicle).order_by(Vehicle.id.asc())
    return _paginate(db, stmt, VehicleOut, page, page_size)


@router.get("/vehicles/live", response_model=list[VehicleOut], tags=["Vehicles"])
def list_live_vehicles(_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[VehicleOut]:
    rows = db.scalars(select(Vehicle).order_by(Vehicle.id.asc())).all()
    return [VehicleOut.model_validate(v) for v in rows]


@router.post("/vehicles", response_model=VehicleOut, status_code=201, tags=["Vehicles"])
def create_vehicle(
    payload: VehicleCreateIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> VehicleOut:
    if db.scalar(select(Vehicle).where(Vehicle.callsign == payload.callsign.strip())):
        raise AppError("DUPLICATE_CALLSIGN", "Vehicle callsign already exists.", 409)
    v = Vehicle(
        callsign=payload.callsign.strip(),
        vehicle_type=payload.vehicle_type,
        driver_id=payload.driver_id,
        capacity_kg=payload.capacity_kg,
        lat=payload.lat,
        lon=payload.lon,
        status="IDLE",
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return VehicleOut.model_validate(v)


@router.patch("/vehicles/{vehicle_id}", response_model=VehicleOut, tags=["Vehicles"])
def update_vehicle(
    vehicle_id: int,
    payload: VehicleUpdateIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> VehicleOut:
    v = db.get(Vehicle, vehicle_id)
    if not v:
        raise AppError("NOT_FOUND", "Vehicle not found.", 404)
    if payload.driver_id is not None:
        v.driver_id = payload.driver_id
    if payload.capacity_kg is not None:
        v.capacity_kg = payload.capacity_kg
    if payload.current_load_kg is not None:
        v.current_load_kg = payload.current_load_kg
    if payload.status is not None:
        v.status = payload.status
    db.commit()
    db.refresh(v)
    broadcaster.publish("vehicle_update", {"id": v.id, "callsign": v.callsign, "lat": v.lat, "lon": v.lon, "status": v.status})
    return VehicleOut.model_validate(v)


@router.delete("/vehicles/{vehicle_id}", tags=["Vehicles"])
def delete_vehicle(
    vehicle_id: int,
    _user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    v = db.get(Vehicle, vehicle_id)
    if not v:
        raise AppError("NOT_FOUND", "Vehicle not found.", 404)
    db.delete(v)
    db.commit()
    return {"message": "Vehicle removed."}


@router.post("/vehicles/{vehicle_id}/location", response_model=VehicleOut, tags=["Vehicles"])
def ping_vehicle_location(
    vehicle_id: int,
    payload: VehicleLocationPingIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR", "DRIVER")),
    db: Session = Depends(get_db),
) -> VehicleOut:
    v = db.get(Vehicle, vehicle_id)
    if not v:
        raise AppError("NOT_FOUND", "Vehicle not found.", 404)
    now = datetime.now(timezone.utc)
    v.lat = payload.lat
    v.lon = payload.lon
    v.speed_kmh = payload.speed_kmh
    v.heading = payload.heading
    v.last_ping = now
    if v.status == "OFFLINE":
        v.status = "IDLE"
    db.add(VehicleLocationHistory(vehicle_id=v.id, lat=payload.lat, lon=payload.lon, speed_kmh=payload.speed_kmh))
    db.commit()
    db.refresh(v)
    broadcaster.publish("vehicle_update", {
        "id": v.id, "callsign": v.callsign, "vehicle_type": v.vehicle_type,
        "lat": v.lat, "lon": v.lon, "speed_kmh": v.speed_kmh, "heading": v.heading,
        "status": v.status, "last_ping": now.isoformat(),
    })
    return VehicleOut.model_validate(v)


# ==================== WAREHOUSES & INVENTORY ====================
@router.get("/warehouses", response_model=list[WarehouseOut], tags=["Warehouses & Inventory"])
def list_warehouses(_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[WarehouseOut]:
    rows = db.scalars(select(Warehouse).order_by(Warehouse.id.asc())).all()
    return [WarehouseOut.model_validate(w) for w in rows]


@router.post("/warehouses", response_model=WarehouseOut, status_code=201, tags=["Warehouses & Inventory"])
def create_warehouse(
    payload: WarehouseCreateIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> WarehouseOut:
    name = payload.name.strip()
    code = payload.code.strip().upper()
    if db.scalar(select(Warehouse).where(or_(Warehouse.name == name, Warehouse.code == code))):
        raise AppError("DUPLICATE_WAREHOUSE", "Warehouse name or code already exists.", 409)
    w = Warehouse(
        name=name,
        code=code,
        lat=payload.lat,
        lon=payload.lon,
        address=payload.address.strip(),
        capacity_units=payload.capacity_units,
    )
    db.add(w)
    db.commit()
    db.refresh(w)
    return WarehouseOut.model_validate(w)


@router.get("/inventory", response_model=PaginatedResponse, tags=["Warehouses & Inventory"])
def list_inventory(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    warehouse_id: int | None = None,
    category: str | None = None,
    low_stock_only: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    stmt = select(InventoryItem).order_by(InventoryItem.priority.asc(), InventoryItem.id.asc())
    if warehouse_id:
        stmt = stmt.where(InventoryItem.warehouse_id == warehouse_id)
    if category:
        stmt = stmt.where(InventoryItem.category == category.lower())
    if low_stock_only:
        stmt = stmt.where(InventoryItem.quantity <= InventoryItem.min_threshold)
    return _paginate(db, stmt, InventoryItemOut, page, page_size)


@router.get("/inventory/availability", tags=["Warehouses & Inventory"])
def check_availability(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    item: str | None = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    matches = orchestrator.inventory_scout.available_near(db, lat, lon, item)
    return {"lat": lat, "lon": lon, "item": item, "matches": matches}


@router.post("/inventory", response_model=InventoryItemOut, status_code=201, tags=["Warehouses & Inventory"])
def create_inventory_item(
    payload: InventoryCreateIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    if not db.get(Warehouse, payload.warehouse_id):
        raise AppError("NOT_FOUND", "Warehouse not found.", 404)
    item = InventoryItem(
        warehouse_id=payload.warehouse_id,
        category=payload.category.strip().lower(),
        name=payload.name.strip(),
        quantity=payload.quantity,
        unit=payload.unit.strip(),
        min_threshold=payload.min_threshold,
        expiry_date=payload.expiry_date,
        priority=payload.priority,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return InventoryItemOut.model_validate(item)


@router.patch("/inventory/{item_id}", response_model=InventoryItemOut, tags=["Warehouses & Inventory"])
def update_inventory_item(
    item_id: int,
    payload: InventoryUpdateIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    item = db.get(InventoryItem, item_id)
    if not item:
        raise AppError("NOT_FOUND", "Inventory item not found.", 404)
    if payload.quantity is not None:
        item.quantity = payload.quantity
    if payload.min_threshold is not None:
        item.min_threshold = payload.min_threshold
    if payload.expiry_date is not None:
        item.expiry_date = payload.expiry_date
    if payload.priority is not None:
        item.priority = payload.priority
    db.commit()
    db.refresh(item)
    return InventoryItemOut.model_validate(item)


@router.delete("/inventory/{item_id}", tags=["Warehouses & Inventory"])
def delete_inventory_item(
    item_id: int,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    item = db.get(InventoryItem, item_id)
    if not item:
        raise AppError("NOT_FOUND", "Inventory item not found.", 404)
    db.delete(item)
    db.commit()
    return {"message": "Inventory item deleted."}


# ==================== RELIEF REQUESTS ====================
@router.get("/requests", response_model=PaginatedResponse, tags=["Requests"])
def list_requests(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    mine_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    stmt = select(ReliefRequest).order_by(desc(ReliefRequest.created_at))
    if mine_only or current_user.role == "REQUESTER":
        stmt = stmt.where(ReliefRequest.requester_id == current_user.id)
    if status_filter:
        stmt = stmt.where(ReliefRequest.status == status_filter)
    return _paginate(db, stmt, ReliefRequestOut, page, page_size)


@router.post("/requests", response_model=ReliefRequestOut, status_code=201, tags=["Requests"])
def create_request(
    payload: ReliefRequestCreateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReliefRequestOut:
    # Auto-tag nearest zone
    zones = db.scalars(select(Zone)).all()
    nearest_zone_id = None
    if zones:
        nearest = min(zones, key=lambda z: haversine_km(payload.lat, payload.lon, z.center_lat, z.center_lon))
        nearest_zone_id = nearest.id

    req = ReliefRequest(
        requester_id=current_user.id,
        zone_id=nearest_zone_id,
        item_category=payload.item_category.strip().lower(),
        item_name=payload.item_name.strip(),
        quantity=payload.quantity,
        unit=payload.unit.strip(),
        people_affected=payload.people_affected,
        urgency=payload.urgency,
        status="PENDING",
        lat=payload.lat,
        lon=payload.lon,
        address_label=payload.address_label.strip() or f"{payload.lat:.4f}, {payload.lon:.4f}",
        notes=payload.notes.strip(),
    )
    db.add(req)
    db.flush()
    db.add(Notification(
        role_target="COORDINATOR",
        title=f"New {req.urgency} Request: {req.item_name}",
        message=f"{req.quantity} {req.unit} needed for {req.people_affected} people at {req.address_label}.",
        severity=req.urgency,
        link="/orders",
    ))
    record_agent_event(
        db,
        "OrderCoordinator",
        "New relief request queued",
        f"Received {req.urgency} request #{req.id} ({req.quantity} {req.unit} {req.item_name} for {req.people_affected} people).",
        "INFO",
        {"request_id": req.id},
    )
    db.commit()
    db.refresh(req)
    broadcaster.publish("request_update", {"id": req.id, "status": req.status, "urgency": req.urgency})
    return ReliefRequestOut.model_validate(req)


@router.patch("/requests/{request_id}", response_model=ReliefRequestOut, tags=["Requests"])
def update_request(
    request_id: int,
    payload: ReliefRequestUpdateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReliefRequestOut:
    req = db.get(ReliefRequest, request_id)
    if not req:
        raise AppError("NOT_FOUND", "Relief request not found.", 404)
    if current_user.role == "REQUESTER":
        if req.requester_id != current_user.id:
            raise AppError("FORBIDDEN", "You can only update your own requests.", 403)
        if payload.status is not None and payload.status != "CANCELLED":
            raise AppError("FORBIDDEN", "Requesters can only cancel their own requests.", 403)
    if payload.status is not None:
        req.status = payload.status
    if payload.urgency is not None:
        req.urgency = payload.urgency
    if payload.notes is not None:
        req.notes = payload.notes.strip()
    db.commit()
    db.refresh(req)
    broadcaster.publish("request_update", {"id": req.id, "status": req.status})
    return ReliefRequestOut.model_validate(req)


# ==================== DISPATCH ORDERS ====================
def _load_order(db: Session, order_id: int) -> DispatchOrder:
    order = db.scalar(
        select(DispatchOrder)
        .options(selectinload(DispatchOrder.items), selectinload(DispatchOrder.route))
        .where(DispatchOrder.id == order_id)
    )
    if not order:
        raise AppError("NOT_FOUND", "Dispatch order not found.", 404)
    return order


@router.get("/orders", response_model=PaginatedResponse, tags=["Orders"])
def list_orders(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    driver_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    stmt = (
        select(DispatchOrder)
        .options(selectinload(DispatchOrder.items), selectinload(DispatchOrder.route))
        .order_by(desc(DispatchOrder.created_at))
    )
    if driver_only or current_user.role == "DRIVER":
        stmt = stmt.where(or_(DispatchOrder.driver_id == current_user.id, DispatchOrder.status.in_(["APPROVED", "ASSIGNED", "IN_TRANSIT"])))
    if status_filter:
        stmt = stmt.where(DispatchOrder.status == status_filter)
    total = db.scalar(select(func.count()).select_from(select(DispatchOrder.id).where(stmt.whereclause).subquery() if stmt.whereclause is not None else select(DispatchOrder.id).subquery())) or 0
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return PaginatedResponse(
        items=[DispatchOrderOut.model_validate(r).model_dump() for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/orders/{order_id}/approve", response_model=DispatchOrderOut, tags=["Orders"])
def approve_order(
    order_id: int,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> DispatchOrderOut:
    order = _load_order(db, order_id)
    if order.status not in ("PENDING", "APPROVED"):
        raise AppError("INVALID_TRANSITION", f"Cannot approve order in status {order.status}.", 400)
    veh: Vehicle | None = None
    if order.vehicle_id:
        veh = db.get(Vehicle, order.vehicle_id)
        if veh and veh.status in ("EN_ROUTE", "OFFLINE"):
            raise AppError("VEHICLE_UNAVAILABLE", f"Assigned vehicle {veh.callsign} is currently {veh.status}. Reassign before approving.", 400)
    # If vehicle already pre-staged, advance to ASSIGNED so driver sees it immediately
    next_status = "ASSIGNED" if veh else "APPROVED"
    order.status = next_status
    for it in order.items:
        req = db.get(ReliefRequest, it.request_id)
        if req:
            req.status = next_status
    if veh:
        veh.status = "LOADING"
        if order.route and order.route.geojson and not veh.current_route_geojson:
            veh.current_route_geojson = order.route.geojson
        if not order.driver_id and veh.driver_id:
            order.driver_id = veh.driver_id
    if order.driver_id:
        db.add(Notification(
            user_id=order.driver_id,
            role_target="DRIVER",
            title=f"Dispatch Approved: {order.order_code}",
            message="Order approved by Coordinator. Ready for trip start in Driver View.",
            severity="HIGH",
            link="/driver",
        ))
    record_agent_event(db, "OrderCoordinator", f"Order {order.order_code} approved", f"Coordinator approved {order.order_code} -> {next_status}.", "INFO")
    db.commit()
    order = _load_order(db, order_id)
    broadcaster.publish("order_update", {"id": order.id, "order_code": order.order_code, "status": order.status})
    if veh:
        broadcaster.publish("vehicle_update", {"id": veh.id, "callsign": veh.callsign, "lat": veh.lat, "lon": veh.lon, "status": veh.status})
    return DispatchOrderOut.model_validate(order)


@router.post("/orders/{order_id}/assign", response_model=DispatchOrderOut, tags=["Orders"])
def assign_order(
    order_id: int,
    payload: OrderAssignIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> DispatchOrderOut:
    order = _load_order(db, order_id)
    if order.status in ("DELIVERED", "CANCELLED"):
        raise AppError("INVALID_TRANSITION", f"Cannot assign vehicle to order in status {order.status}.", 400)
    veh = db.get(Vehicle, payload.vehicle_id)
    if not veh:
        raise AppError("NOT_FOUND", "Vehicle not found.", 404)
    if veh.id != order.vehicle_id and veh.status in ("EN_ROUTE", "OFFLINE"):
        raise AppError("VEHICLE_UNAVAILABLE", f"Vehicle {veh.callsign} is currently {veh.status}.", 400)

    prev_veh: Vehicle | None = None
    if order.vehicle_id and order.vehicle_id != veh.id:
        prev_veh = db.get(Vehicle, order.vehicle_id)
        if prev_veh and prev_veh.status == "LOADING":
            prev_veh.status = "IDLE"
            prev_veh.current_load_kg = 0.0
            prev_veh.current_route_geojson = ""
            prev_veh.route_progress = 0.0

    order.vehicle_id = veh.id
    order.driver_id = payload.driver_id if payload.driver_id is not None else veh.driver_id
    order.status = "ASSIGNED"
    veh.status = "LOADING"
    if order.route and order.route.geojson:
        veh.current_route_geojson = order.route.geojson
    for it in order.items:
        req = db.get(ReliefRequest, it.request_id)
        if req:
            req.status = "ASSIGNED"
    db.commit()
    order = _load_order(db, order_id)
    broadcaster.publish("order_update", {"id": order.id, "order_code": order.order_code, "status": order.status})
    if prev_veh:
        broadcaster.publish("vehicle_update", {"id": prev_veh.id, "callsign": prev_veh.callsign, "lat": prev_veh.lat, "lon": prev_veh.lon, "status": prev_veh.status})
    broadcaster.publish("vehicle_update", {"id": veh.id, "callsign": veh.callsign, "lat": veh.lat, "lon": veh.lon, "status": veh.status})
    return DispatchOrderOut.model_validate(order)


@router.post("/orders/{order_id}/status", response_model=DispatchOrderOut, tags=["Orders"])
def update_order_status(
    order_id: int,
    payload: OrderStatusIn,
    current_user: User = Depends(require_roles("ADMIN", "COORDINATOR", "DRIVER")),
    db: Session = Depends(get_db),
) -> DispatchOrderOut:
    order = _load_order(db, order_id)
    if order.status in ("DELIVERED", "CANCELLED"):
        raise AppError("INVALID_TRANSITION", f"Order {order.order_code} is already {order.status}.", 400)
    new_st = payload.status
    if current_user.role == "DRIVER":
        if new_st not in ("IN_TRANSIT", "DELIVERED", "FAILED"):
            raise AppError("FORBIDDEN", "Drivers can only set status to IN_TRANSIT, DELIVERED, or FAILED.", 403)
        if order.driver_id is not None and order.driver_id != current_user.id:
            raise AppError("FORBIDDEN", "You can only update orders assigned to you.", 403)
        if order.driver_id is None and order.status not in ("APPROVED", "ASSIGNED"):
            raise AppError("FORBIDDEN", "Order must be approved or assigned before a driver can start it.", 403)
    order.status = new_st
    if payload.failure_reason:
        order.failure_reason = payload.failure_reason.strip()

    veh = db.get(Vehicle, order.vehicle_id) if order.vehicle_id else None
    if veh:
        if new_st == "IN_TRANSIT":
            if not order.route and order.items:
                first_req = db.get(ReliefRequest, order.items[0].request_id)
                wh = db.get(Warehouse, order.warehouse_id)
                if first_req and wh:
                    plan = orchestrator.route_planner.plan_route(
                        db, wh.lat, wh.lon, first_req.lat, first_req.lon, vehicle_type=veh.vehicle_type, persist=True
                    )
                    if plan.get("record_id"):
                        order.route_id = plan["record_id"]
                        order.route = db.get(RouteRecord, plan["record_id"])
            veh.status = "EN_ROUTE"
            veh.speed_kmh = 38.0
            if order.route and order.route.geojson:
                veh.current_route_geojson = order.route.geojson
                veh.route_progress = 0.05
            if not order.driver_id:
                order.driver_id = current_user.id
        elif new_st in ("DELIVERED", "FAILED", "CANCELLED"):
            veh.status = "IDLE"
            veh.speed_kmh = 0.0
            veh.current_load_kg = 0.0
            veh.current_route_geojson = ""
            veh.route_progress = 0.0

    for it in order.items:
        req = db.get(ReliefRequest, it.request_id)
        if req:
            req.status = new_st
            db.add(Notification(
                user_id=req.requester_id,
                role_target="REQUESTER",
                title=f"Delivery {order.order_code}: {new_st}",
                message=f"Your relief request for {req.item_name} is now {new_st}." + (f" Note: {order.failure_reason}" if order.failure_reason else ""),
                severity="CRITICAL" if new_st == "FAILED" else "INFO",
                link="/requests",
            ))

    if new_st == "FAILED":
        db.add(Notification(
            role_target="COORDINATOR",
            title=f"Delivery Issue Reported: {order.order_code}",
            message=order.failure_reason or "Driver reported a delivery obstruction.",
            severity="CRITICAL",
            link="/orders",
        ))

    record_agent_event(db, "FleetTracker", f"Order {order.order_code} -> {new_st}", f"Status updated by {current_user.full_name} ({current_user.role}).", "WARN" if new_st == "FAILED" else "INFO")
    db.commit()
    order = _load_order(db, order_id)
    broadcaster.publish("order_update", {"id": order.id, "order_code": order.order_code, "status": order.status})
    if veh:
        broadcaster.publish("vehicle_update", {"id": veh.id, "callsign": veh.callsign, "lat": veh.lat, "lon": veh.lon, "status": veh.status})
    return DispatchOrderOut.model_validate(order)


@router.post("/orders/{order_id}/cancel", response_model=DispatchOrderOut, tags=["Orders"])
def cancel_order(
    order_id: int,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> DispatchOrderOut:
    order = _load_order(db, order_id)
    if order.status in ("DELIVERED", "CANCELLED"):
        raise AppError("INVALID_TRANSITION", f"Cannot cancel order in status {order.status}.", 400)
    order.status = "CANCELLED"
    veh: Vehicle | None = None
    if order.vehicle_id:
        veh = db.get(Vehicle, order.vehicle_id)
        if veh:
            veh.status = "IDLE"
            veh.speed_kmh = 0.0
            veh.current_load_kg = 0.0
            veh.current_route_geojson = ""
            veh.route_progress = 0.0
    for it in order.items:
        inv = db.scalar(
            select(InventoryItem).where(
                InventoryItem.warehouse_id == order.warehouse_id,
                InventoryItem.category == it.item_category,
            )
        )
        if inv:
            inv.quantity += it.quantity
        req = db.get(ReliefRequest, it.request_id)
        if req and req.status not in ("DELIVERED",):
            req.status = "CANCELLED"
    db.commit()
    order = _load_order(db, order_id)
    broadcaster.publish("order_update", {"id": order.id, "order_code": order.order_code, "status": "CANCELLED"})
    if veh:
        broadcaster.publish("vehicle_update", {"id": veh.id, "callsign": veh.callsign, "lat": veh.lat, "lon": veh.lon, "status": veh.status})
    return DispatchOrderOut.model_validate(order)


# ==================== ROUTES ====================
@router.post("/routes/plan", response_model=RoutePlanOut, tags=["Routes"])
def plan_route(
    payload: RoutePlanIn,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RoutePlanOut:
    res = orchestrator.route_planner.plan_route(
        db,
        payload.origin_lat,
        payload.origin_lon,
        payload.dest_lat,
        payload.dest_lon,
        vehicle_type=payload.vehicle_type,
        persist=True,
    )
    db.commit()
    return RoutePlanOut(**res)


# ==================== SWARM & AGENTS ====================
@router.get("/swarm/status", tags=["Swarm"])
def swarm_status(_user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "autonomous_mode": orchestrator.autonomous_mode,
        "auto_approve": orchestrator.order_coordinator.auto_approve,
        "simulate_fleet": settings.SIMULATE_FLEET,
        "llm": llm_service.get_status(),
        "agents": [ag.snapshot() for ag in orchestrator.all_agents()],
    }


@router.post("/swarm/run-cycle", tags=["Swarm"])
def run_swarm_cycle(
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return orchestrator.run_cycle(db)


@router.post("/swarm/toggle", tags=["Swarm"])
def toggle_swarm(
    payload: SwarmToggleIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.autonomous_mode is not None:
        orchestrator.autonomous_mode = payload.autonomous_mode
    if payload.auto_approve is not None:
        orchestrator.order_coordinator.auto_approve = payload.auto_approve
    if payload.simulate_fleet is not None:
        settings.SIMULATE_FLEET = payload.simulate_fleet
    record_agent_event(
        db,
        "Orchestrator",
        "Swarm settings updated",
        f"autonomous_mode={orchestrator.autonomous_mode}, auto_approve={orchestrator.order_coordinator.auto_approve}, simulate_fleet={settings.SIMULATE_FLEET}",
    )
    db.commit()
    return {
        "autonomous_mode": orchestrator.autonomous_mode,
        "auto_approve": orchestrator.order_coordinator.auto_approve,
        "simulate_fleet": settings.SIMULATE_FLEET,
    }


@router.post("/swarm/agents/{agent_name}/toggle", tags=["Swarm"])
def toggle_agent(
    agent_name: str,
    payload: AgentToggleIn,
    _user: User = Depends(require_roles("ADMIN", "COORDINATOR")),
) -> dict[str, Any]:
    ag = orchestrator.get_agent(agent_name)
    if not ag:
        raise AppError("NOT_FOUND", f"Agent '{agent_name}' not found.", 404)
    ag.enabled = payload.enabled
    ag.log(f"Agent {'enabled' if payload.enabled else 'disabled'} by operator.")
    return ag.snapshot()


@router.get("/swarm/events", response_model=PaginatedResponse, tags=["Swarm"])
def list_swarm_events(
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    agent_name: str | None = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse:
    stmt = select(AgentEvent).order_by(desc(AgentEvent.created_at), desc(AgentEvent.id))
    if agent_name:
        stmt = stmt.where(AgentEvent.agent_name == agent_name)
    return _paginate(db, stmt, AgentEventOut, page, page_size)


@router.get("/swarm/report", tags=["Swarm"])
def get_swarm_report(_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return orchestrator.generate_situation_report(db)


# ==================== NOTIFICATIONS & GEOCODE ====================
@router.get("/notifications", response_model=list[NotificationOut], tags=["Notifications"])
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    rows = db.scalars(
        select(Notification)
        .where(
            or_(
                Notification.user_id == current_user.id,
                Notification.role_target == current_user.role,
                (Notification.user_id.is_(None) & Notification.role_target.is_(None)),
            )
        )
        .order_by(desc(Notification.created_at))
        .limit(30)
    ).all()
    return [NotificationOut.model_validate(n) for n in rows]


@router.post("/notifications/{notif_id}/read", tags=["Notifications"])
def mark_notification_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    n = db.get(Notification, notif_id)
    if not n:
        raise AppError("NOT_FOUND", "Notification not found.", 404)
    allowed = (
        n.user_id == current_user.id
        or n.role_target == current_user.role
        or (n.user_id is None and n.role_target is None)
        or current_user.role == "ADMIN"
    )
    if not allowed:
        raise AppError("FORBIDDEN", "Cannot modify another user's notification.", 403)
    n.is_read = True
    db.commit()
    return {"message": "Marked read."}


@router.post("/notifications/read-all", tags=["Notifications"])
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    rows = db.scalars(
        select(Notification).where(
            Notification.is_read == False,  # noqa: E712
            or_(
                Notification.user_id == current_user.id,
                Notification.role_target == current_user.role,
                (Notification.user_id.is_(None) & Notification.role_target.is_(None)),
            ),
        )
    ).all()
    for n in rows:
        n.is_read = True
    db.commit()
    return {"message": "All notifications marked read."}


@router.get("/geocode", tags=["Routes"])
def geocode_place(q: str = Query(..., min_length=2), _user: User = Depends(get_current_user)) -> dict[str, Any]:
    res = geocode_nominatim(q)
    if not res:
        raise AppError("GEOCODE_NOT_FOUND", "No matching location found.", 404)
    return res


# ==================== SSE STREAM ====================
@router.get("/stream", tags=["Realtime"])
async def sse_stream(request: Request, token: str | None = Query(default=None)):
    """Server-Sent Events stream with 20-second heartbeat for live fleet, alerts, orders, and agent events."""
    auth_header = request.headers.get("Authorization", "")
    bearer_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None
    effective_token = token or bearer_token
    if not effective_token:
        raise AppError("UNAUTHORIZED", "Authentication required.", status.HTTP_401_UNAUTHORIZED)
    decode_token(effective_token, expected_type="access")
    sub = broadcaster.subscribe()
    _, queue = sub

    async def event_generator():
        try:
            yield f"event: connected\ndata: {json.dumps({'status': 'live', 'ts': datetime.now(timezone.utc).isoformat()})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"event: {msg['event']}\ndata: {json.dumps(msg['data'])}\n\n"
                except asyncio.TimeoutError:
                    yield f": heartbeat {datetime.now(timezone.utc).isoformat()}\n\n"
        finally:
            broadcaster.unsubscribe(sub)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
