import asyncio
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import logging
import math
import threading
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AgentEvent,
    Alert,
    DispatchOrder,
    DispatchOrderItem,
    InventoryItem,
    Notification,
    ReliefRequest,
    RouteRecord,
    Vehicle,
    VehicleLocationHistory,
    Warehouse,
    Zone,
)
from app.services.external import (
    compute_hazard_score,
    fetch_open_meteo,
    fetch_osrm_routes,
    haversine_km,
    point_to_segment_km,
)
from app.services.llm import llm_service

logger = logging.getLogger("swarmcore.agents")

ITEM_PRIORITY_WEIGHT = {
    "medicine": 40,
    "medical kits": 38,
    "water": 32,
    "food": 24,
    "tents": 16,
    "blankets": 14,
    "fuel": 12,
}
URGENCY_WEIGHT = {"CRITICAL": 100, "HIGH": 65, "MEDIUM": 35, "LOW": 15}


class SSEBroadcaster:
    """Thread-safe asyncio pub/sub fan-out for Server-Sent Events."""

    def __init__(self) -> None:
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        entry = (loop, q)
        self._subscribers.add(entry)
        return entry

    def unsubscribe(self, entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue]) -> None:
        self._subscribers.discard(entry)

    def publish(self, event_type: str, data: dict[str, Any]) -> None:
        payload = {"event": event_type, "data": data, "ts": datetime.now(timezone.utc).isoformat()}
        dead: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        for entry in list(self._subscribers):
            loop, q = entry
            try:
                if loop.is_closed():
                    dead.append(entry)
                    continue
                loop.call_soon_threadsafe(self._put_nowait_safe, q, payload)
            except Exception:
                dead.append(entry)
        for d in dead:
            self._subscribers.discard(d)

    @staticmethod
    def _put_nowait_safe(q: asyncio.Queue, payload: dict[str, Any]) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        q.put_nowait(payload)


broadcaster = SSEBroadcaster()


def record_agent_event(
    db: Session,
    agent_name: str,
    action: str,
    reasoning: str,
    level: str = "INFO",
    payload: dict[str, Any] | None = None,
) -> AgentEvent:
    ev = AgentEvent(
        agent_name=agent_name,
        level=level,
        action=action,
        reasoning=reasoning,
        payload_json=json.dumps(payload or {}),
    )
    db.add(ev)
    db.flush()
    broadcaster.publish(
        "agent_event",
        {
            "id": ev.id,
            "agent_name": ev.agent_name,
            "level": ev.level,
            "action": ev.action,
            "reasoning": ev.reasoning,
            "created_at": ev.created_at.isoformat() if ev.created_at else datetime.now(timezone.utc).isoformat(),
        },
    )
    return ev


@dataclass
class BaseAgent:
    name: str
    description: str
    status: str = "idle"
    enabled: bool = True
    last_run: datetime | None = None
    last_error: str | None = None
    logs: deque[str] = field(default_factory=lambda: deque(maxlen=40))

    def log(self, msg: str) -> None:
        stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
        self.logs.appendleft(f"[{stamp}] {msg}")

    def snapshot(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "status": self.status,
            "enabled": self.enabled,
            "last_run": self.last_run.isoformat() if self.last_run else None,
            "last_error": self.last_error,
            "logs": list(self.logs)[:15],
        }


class WeatherSentinel(BaseAgent):
    """Polls Open-Meteo per zone, scores weather hazards 0-100, and manages WEATHER alerts."""

    def __init__(self) -> None:
        super().__init__(
            name="WeatherSentinel",
            description="Monitors Open-Meteo rainfall, wind gusts & weather codes to score zone hazards.",
        )

    def run(self, db: Session, input_data: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.enabled:
            return {"skipped": True}
        self.status = "running"
        settings = get_settings()
        updated_zones: list[dict[str, Any]] = []
        created_alerts = 0
        try:
            zones = db.scalars(select(Zone)).all()
            for zone in zones:
                wx = fetch_open_meteo(zone.center_lat, zone.center_lon)
                score, severity, summary = compute_hazard_score(
                    wx["rain_mm"], wx["wind_gusts_kmh"], wx["weather_code"]
                )
                # Respect active non-weather hazard alerts (e.g. storm surge/flood) pinned to the zone
                pinned_critical = db.scalar(
                    select(Alert).where(
                        Alert.zone_id == zone.id,
                        Alert.is_active == True,  # noqa: E712
                        Alert.severity == "CRITICAL",
                        Alert.category != "WEATHER",
                    )
                )
                effective_score = max(score, 74) if pinned_critical else score
                zone.hazard_score = effective_score
                zone.is_safe = effective_score < settings.HAZARD_UNSAFE_THRESHOLD and pinned_critical is None
                zone.weather_summary = f"{summary} [{wx['source']}]"
                zone.last_weather_json = json.dumps(wx)
                zone.last_weather_check = datetime.now(timezone.utc)

                # Manage WEATHER alert per zone
                existing_wx_alert = db.scalar(
                    select(Alert).where(
                        Alert.zone_id == zone.id,
                        Alert.category == "WEATHER",
                        Alert.is_active == True,  # noqa: E712
                    )
                )
                if score >= 30:
                    if existing_wx_alert:
                        existing_wx_alert.severity = severity
                        existing_wx_alert.message = f"Live telemetry ({wx['source']}): {summary}. Hazard score {score}/100."
                    else:
                        al = Alert(
                            zone_id=zone.id,
                            title=f"Weather Advisory: {zone.name}",
                            severity=severity,
                            category="WEATHER",
                            message=f"Live telemetry ({wx['source']}): {summary}. Hazard score {score}/100.",
                            is_active=True,
                        )
                        db.add(al)
                        db.flush()
                        created_alerts += 1
                        broadcaster.publish("alert_update", {"id": al.id, "title": al.title, "severity": al.severity})
                elif existing_wx_alert:
                    existing_wx_alert.is_active = False

                updated_zones.append({"zone": zone.name, "score": effective_score, "is_safe": zone.is_safe, "source": wx["source"]})

            # Ensure at least one WeatherSentinel observation alert exists when weather is calm everywhere
            any_wx = db.scalar(select(Alert).where(Alert.category == "WEATHER", Alert.is_active == True))  # noqa: E712
            if any_wx is None and zones:
                al = Alert(
                    zone_id=zones[0].id,
                    title=f"WeatherSentinel Telemetry Active: {zones[0].region_name}",
                    severity="LOW",
                    category="WEATHER",
                    message=f"Live Open-Meteo sweep complete across {len(zones)} zones. {zones[0].name}: {zones[0].weather_summary}.",
                    is_active=True,
                )
                db.add(al)
                db.flush()
                created_alerts += 1
                broadcaster.publish("alert_update", {"id": al.id, "title": al.title, "severity": al.severity})

            reasoning = (
                f"Checked Open-Meteo telemetry for {len(zones)} zones; "
                f"unsafe zones: {[z['zone'] for z in updated_zones if not z['is_safe']] or ['None']}. "
                f"Created {created_alerts} weather alerts."
            )
            record_agent_event(db, self.name, "Weather sweep completed", reasoning, "INFO", {"zones": updated_zones})
            self.log(reasoning)
            self.last_run = datetime.now(timezone.utc)
            self.status = "idle"
            self.last_error = None
            return {"zones": updated_zones, "created_alerts": created_alerts}
        except Exception as exc:
            self.status = "error"
            self.last_error = str(exc)
            self.log(f"Error: {exc}")
            record_agent_event(db, self.name, "Weather sweep failed", f"Fallback triggered due to error: {exc}", "ERROR")
            return {"error": str(exc)}


class FleetTracker(BaseAgent):
    """Tracks GPS pings, detects stale offline vehicles (>10m), and simulates demo fleet routes."""

    def __init__(self) -> None:
        super().__init__(
            name="FleetTracker",
            description="Ingests vehicle GPS pings, flags offline units after 10 minutes, and animates simulated fleet routes.",
        )

    @staticmethod
    def _ensure_route(vehicle: Vehicle, db: Session) -> list[list[float]]:
        if vehicle.current_route_geojson:
            try:
                data = json.loads(vehicle.current_route_geojson)
                coords = data.get("coordinates", [])
                if len(coords) >= 2:
                    return coords
            except Exception:
                pass
        # Build a realistic loop route around current location
        lat, lon = vehicle.lat, vehicle.lon
        coords = [
            [round(lon, 5), round(lat, 5)],
            [round(lon + 0.012, 5), round(lat + 0.008, 5)],
            [round(lon + 0.022, 5), round(lat - 0.004, 5)],
            [round(lon + 0.009, 5), round(lat - 0.014, 5)],
            [round(lon, 5), round(lat, 5)],
        ]
        vehicle.current_route_geojson = json.dumps({"type": "LineString", "coordinates": coords})
        return coords

    def step_simulation(self, db: Session, step_fraction: float = 0.06, commit: bool = True) -> list[dict[str, Any]]:
        """Advance EN_ROUTE vehicles slightly along their GeoJSON path and emit SSE updates."""
        settings = get_settings()
        if not settings.SIMULATE_FLEET:
            return []
        moved: list[dict[str, Any]] = []
        now = datetime.now(timezone.utc)
        vehicles = db.scalars(select(Vehicle).where(Vehicle.status == "EN_ROUTE")).all()
        for v in vehicles:
            coords = self._ensure_route(v, db)
            prog = (v.route_progress + step_fraction) % 1.0
            total_segs = len(coords) - 1
            scaled = prog * total_segs
            idx = min(total_segs - 1, int(scaled))
            t = scaled - idx
            lon1, lat1 = coords[idx]
            lon2, lat2 = coords[idx + 1]
            new_lat = lat1 + (lat2 - lat1) * t
            new_lon = lon1 + (lon2 - lon1) * t
            heading = (math.degrees(math.atan2(lon2 - lon1, lat2 - lat1)) + 360.0) % 360.0

            v.lat = round(new_lat, 5)
            v.lon = round(new_lon, 5)
            v.heading = round(heading, 1)
            v.speed_kmh = round(34.0 if v.vehicle_type != "drone" else 58.0, 1)
            v.route_progress = round(prog, 4)
            v.last_ping = now
            moved.append({
                "id": v.id,
                "callsign": v.callsign,
                "vehicle_type": v.vehicle_type,
                "lat": v.lat,
                "lon": v.lon,
                "speed_kmh": v.speed_kmh,
                "heading": v.heading,
                "status": v.status,
                "last_ping": now.isoformat(),
            })
            broadcaster.publish("vehicle_update", moved[-1])
        if moved:
            if commit:
                db.commit()
            else:
                db.flush()
        return moved

    def run(self, db: Session, input_data: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.enabled:
            return {"skipped": True}
        self.status = "running"
        try:
            moved = self.step_simulation(db, step_fraction=0.08, commit=False)
            settings = get_settings()
            now = datetime.now(timezone.utc)
            cutoff = now - timedelta(minutes=10)
            marked_offline: list[str] = []
            for v in db.scalars(select(Vehicle).where(Vehicle.status != "OFFLINE")).all():
                if settings.SIMULATE_FLEET and v.status in ("IDLE", "LOADING"):
                    v.last_ping = now
                    continue
                lp = v.last_ping
                if lp.tzinfo is None:
                    lp = lp.replace(tzinfo=timezone.utc)
                if lp < cutoff:
                    v.status = "OFFLINE"
                    v.speed_kmh = 0.0
                    marked_offline.append(v.callsign)
            db.flush()

            reasoning = (
                f"Updated {len(moved)} active vehicle positions via simulator; "
                f"marked {len(marked_offline)} stale vehicle(s) OFFLINE (>10m without ping)."
            )
            record_agent_event(db, self.name, "Fleet telemetry sync", reasoning, "INFO", {"moved": len(moved), "offline": marked_offline})
            self.log(reasoning)
            self.last_run = now
            self.status = "idle"
            self.last_error = None
            return {"moved": len(moved), "offline": marked_offline}
        except Exception as exc:
            self.status = "error"
            self.last_error = str(exc)
            self.log(f"Error: {exc}")
            return {"error": str(exc)}


class InventoryScout(BaseAgent):
    """Audits warehouse inventory levels, detects shortages vs open requests, and answers proximity queries."""

    def __init__(self) -> None:
        super().__init__(
            name="InventoryScout",
            description="Audits supply stocks across depots, detects low stock vs open demand, and locates nearest supplies.",
        )

    def available_near(self, db: Session, lat: float, lon: float, item_category: str | None = None) -> list[dict[str, Any]]:
        query = select(InventoryItem, Warehouse).join(Warehouse, InventoryItem.warehouse_id == Warehouse.id).where(InventoryItem.quantity > 0)
        if item_category:
            query = query.where(InventoryItem.category == item_category.lower())
        rows = db.execute(query).all()
        results: list[dict[str, Any]] = []
        for item, wh in rows:
            dist = haversine_km(lat, lon, wh.lat, wh.lon)
            results.append({
                "warehouse_id": wh.id,
                "warehouse_name": wh.name,
                "warehouse_code": wh.code,
                "distance_km": dist,
                "item_id": item.id,
                "category": item.category,
                "name": item.name,
                "quantity": item.quantity,
                "unit": item.unit,
                "low_stock": item.quantity <= item.min_threshold,
            })
        results.sort(key=lambda r: (r["distance_km"], -r["quantity"]))
        return results

    def run(self, db: Session, input_data: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.enabled:
            return {"skipped": True}
        self.status = "running"
        try:
            items = db.scalars(select(InventoryItem)).all()
            low_items = [i for i in items if i.quantity <= i.min_threshold]
            open_reqs = db.scalars(select(ReliefRequest).where(ReliefRequest.status.in_(["PENDING", "APPROVED"]))).all()

            demand_by_cat: dict[str, float] = {}
            for r in open_reqs:
                demand_by_cat[r.item_category] = demand_by_cat.get(r.item_category, 0.0) + r.quantity

            stock_by_cat: dict[str, float] = {}
            for i in items:
                stock_by_cat[i.category] = stock_by_cat.get(i.category, 0.0) + i.quantity

            shortages = [
                {"category": cat, "demand": qty, "available": stock_by_cat.get(cat, 0.0)}
                for cat, qty in demand_by_cat.items()
                if stock_by_cat.get(cat, 0.0) < qty
            ]

            reasoning = (
                f"Audited {len(items)} supply lines: {len(low_items)} below minimum threshold "
                f"({', '.join(i.name for i in low_items[:3]) or 'none'}), "
                f"{len(shortages)} category shortages against {len(open_reqs)} open requests."
            )
            record_agent_event(
                db,
                self.name,
                "Inventory & shortage audit",
                reasoning,
                "WARN" if (low_items or shortages) else "INFO",
                {"low_stock_count": len(low_items), "shortages": shortages},
            )
            self.log(reasoning)
            self.last_run = datetime.now(timezone.utc)
            self.status = "idle"
            self.last_error = None
            return {"low_stock_count": len(low_items), "shortages": shortages}
        except Exception as exc:
            self.status = "error"
            self.last_error = str(exc)
            self.log(f"Error: {exc}")
            return {"error": str(exc)}


class RoutePlanner(BaseAgent):
    """Scores OSRM/fallback routes against hazard zones and blocks routes crossing CRITICAL zones."""

    def __init__(self) -> None:
        super().__init__(
            name="RoutePlanner",
            description="Evaluates candidate routes for distance, ETA, and disaster zone overlap; blocks CRITICAL corridors.",
        )

    def plan_route(
        self,
        db: Session,
        origin_lat: float,
        origin_lon: float,
        dest_lat: float,
        dest_lon: float,
        vehicle_type: str = "truck",
        persist: bool = True,
    ) -> dict[str, Any]:
        zones = db.scalars(select(Zone)).all()
        critical_zone_ids = set(
            db.scalars(
                select(Alert.zone_id).where(Alert.is_active == True, Alert.severity == "CRITICAL", Alert.zone_id.is_not(None))  # noqa: E712
            ).all()
        )

        raw_candidates = fetch_osrm_routes(origin_lat, origin_lon, dest_lat, dest_lon)
        evaluated: list[dict[str, Any]] = []

        for idx, cand in enumerate(raw_candidates):
            coords = cand["geojson"].get("coordinates", [])
            crossed_zones: list[str] = []
            max_zone_hazard = 0
            hits_critical = False

            for z in zones:
                z_is_critical = (not z.is_safe) or (z.hazard_score >= 70) or (z.id in critical_zone_ids)
                min_dist = float("inf")
                for i in range(len(coords) - 1):
                    lon_a, lat_a = coords[i]
                    lon_b, lat_b = coords[i + 1]
                    d = point_to_segment_km(z.center_lat, z.center_lon, lat_a, lon_a, lat_b, lon_b)
                    if d < min_dist:
                        min_dist = d
                if min_dist <= z.radius_km:
                    crossed_zones.append(z.name)
                    max_zone_hazard = max(max_zone_hazard, z.hazard_score)
                    # Drones fly above flooded roads; boats handle coastal floodplains if wind < 85
                    if z_is_critical and vehicle_type in ("truck", "van"):
                        hits_critical = True

            # Adjust duration by vehicle speed characteristics
            dur = cand["duration_minutes"]
            if vehicle_type == "drone":
                dur = round(dur * 0.65, 1)
                max_zone_hazard = int(max_zone_hazard * 0.5)
            elif vehicle_type == "boat":
                dur = round(dur * 1.25, 1)

            risk_score = min(100, max(5, int(max_zone_hazard + len(crossed_zones) * 5)))
            is_safe = not hits_critical
            evaluated.append({
                "index": idx,
                "label": cand["label"],
                "distance_km": cand["distance_km"],
                "duration_minutes": dur,
                "risk_score": risk_score,
                "is_safe": is_safe,
                "crossed_zones": crossed_zones,
                "geojson": cand["geojson"],
            })

        safe_candidates = [c for c in evaluated if c["is_safe"]]
        if safe_candidates:
            # Prefer lowest weighted score of risk + ETA
            best = min(safe_candidates, key=lambda c: c["risk_score"] * 1.4 + c["duration_minutes"] * 0.6)
            rec_idx = best["index"]
            status_str = "OK"
            explanation = (
                f"Selected '{best['label']}' ({best['distance_km']} km, ETA {best['duration_minutes']} min, "
                f"risk {best['risk_score']}/100) for {vehicle_type}. "
                + (
                    f"Avoided CRITICAL hazard zones; crosses: {', '.join(best['crossed_zones'])}."
                    if best["crossed_zones"]
                    else "Path stays clear of active hazard zones."
                )
            )
            advice: list[str] = []
        else:
            rec_idx = None
            status_str = "NO_SAFE_ROUTE"
            blocked_names = sorted({zn for c in evaluated for zn in c["crossed_zones"]})
            explanation = (
                f"NO SAFE ROUTE for {vehicle_type}: all {len(evaluated)} candidate corridors intersect CRITICAL "
                f"hazard zone(s) ({', '.join(blocked_names) or 'active critical sector'})."
            )
            advice = [
                "Hold ground dispatch until WeatherSentinel clears the critical alert.",
                "Reassign supply pickup to West Ridge Central Hub (WH-WEST) to bypass the coastal zone.",
                "Deploy rescue boat (RG-BOAT-04) or cargo drone (RG-DRONE-05) for flooded access.",
            ]

        record_id = None
        if persist:
            chosen = evaluated[rec_idx] if rec_idx is not None else evaluated[0]
            rr = RouteRecord(
                origin_lat=origin_lat,
                origin_lon=origin_lon,
                dest_lat=dest_lat,
                dest_lon=dest_lon,
                distance_km=chosen["distance_km"],
                duration_minutes=chosen["duration_minutes"],
                risk_score=chosen["risk_score"],
                is_safe=(status_str == "OK"),
                reason=explanation,
                geojson=json.dumps(chosen["geojson"]),
                alternatives_json=json.dumps(evaluated),
            )
            db.add(rr)
            db.flush()
            record_id = rr.id

            record_agent_event(
                db,
                self.name,
                "Route evaluation" if status_str == "OK" else "NO SAFE ROUTE blocked",
                explanation,
                "WARN" if status_str == "NO_SAFE_ROUTE" else "INFO",
                {"status": status_str, "candidates": len(evaluated)},
            )
        self.last_run = datetime.now(timezone.utc)
        self.log(explanation)
        return {
            "status": status_str,
            "recommended_index": rec_idx,
            "explanation": explanation,
            "alternatives_advice": advice,
            "routes": evaluated,
            "record_id": record_id,
        }


class OrderCoordinator(BaseAgent):
    """Prioritizes open relief requests, batches nearby stops, matches stock & vehicles, and creates DispatchOrders."""

    def __init__(self) -> None:
        super().__init__(
            name="OrderCoordinator",
            description="Ranks relief requests by urgency/lives/wait, matches depots & vehicles, and stages dispatch orders.",
        )
        self.auto_approve: bool = False

    @staticmethod
    def score_request(req: ReliefRequest, now: datetime) -> float:
        urg = URGENCY_WEIGHT.get(req.urgency, 20)
        cat = ITEM_PRIORITY_WEIGHT.get(req.item_category.lower(), 15)
        people_pts = min(50.0, req.people_affected * 0.12)
        created = req.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        wait_mins = max(0.0, (now - created).total_seconds() / 60.0)
        wait_pts = min(30.0, wait_mins * 0.25)
        return round(urg + cat + people_pts + wait_pts, 2)

    def run(self, db: Session, input_data: dict[str, Any] | None = None, route_planner: RoutePlanner | None = None) -> dict[str, Any]:
        if not self.enabled:
            return {"skipped": True}
        self.status = "running"
        planner = route_planner or RoutePlanner()
        now = datetime.now(timezone.utc)
        created_orders: list[str] = []
        held_requests: list[int] = []
        try:
            open_reqs = db.scalars(
                select(ReliefRequest).where(ReliefRequest.status == "PENDING")
            ).all()
            if not open_reqs:
                self.status = "idle"
                self.last_run = now
                return {"created_orders": [], "held_requests": []}

            ranked = sorted(open_reqs, key=lambda r: self.score_request(r, now), reverse=True)
            reserved_veh_ids = set(
                db.scalars(
                    select(DispatchOrder.vehicle_id).where(
                        DispatchOrder.vehicle_id.is_not(None),
                        DispatchOrder.status.in_(["PENDING", "APPROVED", "ASSIGNED", "IN_TRANSIT"]),
                    )
                ).all()
            )
            idle_vehicles = [
                v
                for v in db.scalars(select(Vehicle).where(Vehicle.status == "IDLE")).all()
                if v.id not in reserved_veh_ids
            ]
            warehouses = list(db.scalars(select(Warehouse).where(Warehouse.is_active == True)).all())  # noqa: E712

            processed_ids: set[int] = set()
            existing_codes = db.scalars(select(DispatchOrder.order_code)).all()
            max_seq = 1000
            for code in existing_codes:
                if code.startswith("ORD-") and code[4:].isdigit():
                    max_seq = max(max_seq, int(code[4:]))
            seq = max_seq + 1

            for req in ranked:
                if req.id in processed_ids or not idle_vehicles:
                    continue

                # Find nearest warehouse with stock for this request
                candidate_wh: tuple[Warehouse, InventoryItem, float] | None = None
                for wh in warehouses:
                    inv = db.scalar(
                        select(InventoryItem).where(
                            InventoryItem.warehouse_id == wh.id,
                            InventoryItem.category == req.item_category,
                            InventoryItem.quantity >= req.quantity,
                        )
                    )
                    if inv:
                        d = haversine_km(req.lat, req.lon, wh.lat, wh.lon)
                        if candidate_wh is None or d < candidate_wh[2]:
                            candidate_wh = (wh, inv, d)

                if candidate_wh is None:
                    continue

                wh, inv, _ = candidate_wh
                # Batch nearby pending requests from same warehouse if stock & vehicle capacity permit
                batch: list[tuple[ReliefRequest, InventoryItem]] = [(req, inv)]
                batch_reserved: dict[int, float] = {inv.id: req.quantity}
                est_weight = max(40.0, req.quantity * 2.0)

                for other in ranked:
                    if other.id == req.id or other.id in processed_ids:
                        continue
                    if haversine_km(req.lat, req.lon, other.lat, other.lon) <= 3.5:
                        other_items = db.scalars(
                            select(InventoryItem).where(
                                InventoryItem.warehouse_id == wh.id,
                                InventoryItem.category == other.item_category,
                                InventoryItem.quantity >= other.quantity,
                            )
                        ).all()
                        other_inv = next(
                            (
                                item
                                for item in other_items
                                if (item.quantity - batch_reserved.get(item.id, 0.0)) >= other.quantity
                            ),
                            None,
                        )
                        if other_inv and (est_weight + max(40.0, other.quantity * 2.0)) <= 2400.0:
                            batch.append((other, other_inv))
                            batch_reserved[other_inv.id] = batch_reserved.get(other_inv.id, 0.0) + other.quantity
                            est_weight += max(40.0, other.quantity * 2.0)

                # Pick vehicle near warehouse with enough capacity
                suitable_vehicles = [v for v in idle_vehicles if v.capacity_kg >= est_weight]
                if not suitable_vehicles:
                    # Fallback to largest idle vehicle if batch is slightly big; shrink batch to primary request
                    batch = [(req, inv)]
                    est_weight = max(40.0, req.quantity * 2.0)
                    suitable_vehicles = [v for v in idle_vehicles if v.capacity_kg >= est_weight]
                if not suitable_vehicles:
                    continue

                suitable_vehicles.sort(key=lambda v: haversine_km(wh.lat, wh.lon, v.lat, v.lon))
                chosen_vehicle = suitable_vehicles[0]

                plan = planner.plan_route(
                    db, wh.lat, wh.lon, req.lat, req.lon, vehicle_type=chosen_vehicle.vehicle_type, persist=True
                )
                if plan["status"] == "NO_SAFE_ROUTE":
                    # Try boat/drone if available in idle fleet
                    alt_veh = next((v for v in suitable_vehicles if v.vehicle_type in ("boat", "drone")), None)
                    if alt_veh:
                        chosen_vehicle = alt_veh
                        plan = planner.plan_route(
                            db, wh.lat, wh.lon, req.lat, req.lon, vehicle_type=chosen_vehicle.vehicle_type, persist=True
                        )
                if plan["status"] == "NO_SAFE_ROUTE":
                    held_requests.append(req.id)
                    continue

                rec = plan["routes"][plan["recommended_index"]]
                order_code = f"ORD-{seq}"
                seq += 1
                prio = self.score_request(req, now)
                initial_status = "ASSIGNED" if self.auto_approve else "PENDING"

                reasoning = (
                    f"Ranked priority {prio} ({req.urgency}, {req.people_affected} people). "
                    f"Matched depot {wh.code} and vehicle {chosen_vehicle.callsign} ({chosen_vehicle.vehicle_type}); "
                    f"batched {len(batch)} request(s), ETA {rec['duration_minutes']} min, route risk {rec['risk_score']}/100."
                )

                order = DispatchOrder(
                    order_code=order_code,
                    warehouse_id=wh.id,
                    vehicle_id=chosen_vehicle.id,
                    driver_id=chosen_vehicle.driver_id,
                    route_id=plan["record_id"],
                    status=initial_status,
                    priority_score=prio,
                    eta_minutes=rec["duration_minutes"],
                    risk_score=rec["risk_score"],
                    agent_reasoning=reasoning,
                )
                db.add(order)
                db.flush()

                for b_req, b_inv in batch:
                    db.add(DispatchOrderItem(
                        order_id=order.id,
                        request_id=b_req.id,
                        item_category=b_req.item_category,
                        item_name=b_req.item_name,
                        quantity=b_req.quantity,
                        unit=b_req.unit,
                    ))
                    b_inv.quantity = max(0.0, b_inv.quantity - b_req.quantity)
                    b_req.status = "ASSIGNED" if self.auto_approve else "APPROVED"
                    processed_ids.add(b_req.id)

                if self.auto_approve:
                    chosen_vehicle.status = "LOADING"
                    chosen_vehicle.current_load_kg = est_weight
                    chosen_vehicle.current_route_geojson = json.dumps(rec["geojson"])
                    idle_vehicles.remove(chosen_vehicle)
                else:
                    idle_vehicles.remove(chosen_vehicle)
                    db.add(Notification(
                        role_target="COORDINATOR",
                        title=f"Dispatch {order_code} Ready for Approval",
                        message=reasoning,
                        severity="HIGH" if req.urgency in ("CRITICAL", "HIGH") else "INFO",
                        link="/orders",
                    ))

                created_orders.append(order_code)
                broadcaster.publish("order_update", {"order_code": order_code, "status": initial_status})

            summary = f"Created {len(created_orders)} dispatch order(s) ({', '.join(created_orders) or 'none'}); held {len(held_requests)} unsafe request(s)."
            record_agent_event(db, self.name, "Order matching cycle", summary, "INFO", {"created": created_orders, "held": held_requests})
            self.log(summary)
            self.last_run = now
            self.status = "idle"
            self.last_error = None
            return {"created_orders": created_orders, "held_requests": held_requests}
        except Exception as exc:
            self.status = "error"
            self.last_error = str(exc)
            self.log(f"Error: {exc}")
            return {"error": str(exc)}


class Orchestrator(BaseAgent):
    """Master swarm coordinator running Weather -> Fleet -> Inventory -> Requests/Route -> Dispatch."""

    def __init__(self) -> None:
        super().__init__(
            name="Orchestrator",
            description="Coordinates the full swarm cycle, reroutes/holds active convoys on CRITICAL alerts, and generates Situation Reports.",
        )
        self.autonomous_mode: bool = True
        self._cycle_lock = threading.Lock()
        self.weather_sentinel = WeatherSentinel()
        self.fleet_tracker = FleetTracker()
        self.inventory_scout = InventoryScout()
        self.route_planner = RoutePlanner()
        self.order_coordinator = OrderCoordinator()
        self.latest_report: dict[str, Any] = {
            "summary": "Swarm initialized and awaiting first live situation report.",
            "mode": "rules",
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def all_agents(self) -> list[BaseAgent]:
        return [
            self,
            self.weather_sentinel,
            self.fleet_tracker,
            self.inventory_scout,
            self.route_planner,
            self.order_coordinator,
        ]

    def get_agent(self, name: str) -> BaseAgent | None:
        for ag in self.all_agents():
            if ag.name.lower() == name.lower():
                return ag
        return None

    def check_in_transit_reroutes(self, db: Session) -> list[str]:
        """If a CRITICAL alert intersects an IN_TRANSIT route, attempt reroute or hold vehicle & notify."""
        rerouted_or_held: list[str] = []
        active_orders = db.scalars(
            select(DispatchOrder).where(DispatchOrder.status == "IN_TRANSIT")
        ).all()
        critical_zones = db.scalars(
            select(Zone).where(Zone.is_safe == False)  # noqa: E712
        ).all()
        if not critical_zones or not active_orders:
            return rerouted_or_held

        for order in active_orders:
            if not order.route_id or not order.vehicle_id:
                continue
            route = db.get(RouteRecord, order.route_id)
            vehicle = db.get(Vehicle, order.vehicle_id)
            if not route or not vehicle:
                continue
            try:
                coords = json.loads(route.geojson).get("coordinates", [])
            except Exception:
                coords = []
            intersects = False
            for z in critical_zones:
                for i in range(len(coords) - 1):
                    d = point_to_segment_km(z.center_lat, z.center_lon, coords[i][1], coords[i][0], coords[i + 1][1], coords[i + 1][0])
                    if d <= z.radius_km:
                        intersects = True
                        break
                if intersects:
                    break
            if intersects and vehicle.vehicle_type in ("truck", "van"):
                replan = self.route_planner.plan_route(
                    db, vehicle.lat, vehicle.lon, route.dest_lat, route.dest_lon, vehicle_type=vehicle.vehicle_type, persist=True
                )
                if replan["status"] == "OK":
                    rec = replan["routes"][replan["recommended_index"]]
                    order.route_id = replan["record_id"]
                    order.eta_minutes = rec["duration_minutes"]
                    order.risk_score = rec["risk_score"]
                    vehicle.current_route_geojson = json.dumps(rec["geojson"])
                    vehicle.route_progress = 0.0
                    msg = f"Rerouted {order.order_code} ({vehicle.callsign}) around newly unsafe hazard zone."
                else:
                    vehicle.status = "LOADING"
                    vehicle.speed_kmh = 0.0
                    order.status = "ASSIGNED"
                    msg = f"Held {order.order_code} ({vehicle.callsign}) — no safe ground route past critical zone."
                db.add(Notification(role_target="COORDINATOR", title=f"Swarm Route Intervention: {order.order_code}", message=msg, severity="CRITICAL", link="/orders"))
                if order.driver_id:
                    db.add(Notification(user_id=order.driver_id, role_target="DRIVER", title=f"Route Update: {order.order_code}", message=msg, severity="CRITICAL", link="/driver"))
                record_agent_event(db, self.name, "In-transit safety intervention", msg, "WARN", {"order": order.order_code})
                rerouted_or_held.append(order.order_code)
        return rerouted_or_held

    def generate_situation_report(self, db: Session) -> dict[str, Any]:
        zones = db.scalars(select(Zone)).all()
        alerts = db.scalars(select(Alert).where(Alert.is_active == True)).all()  # noqa: E712
        open_reqs = db.scalars(select(ReliefRequest).where(ReliefRequest.status.in_(["PENDING", "APPROVED", "IN_TRANSIT"]))).all()
        vehicles = db.scalars(select(Vehicle)).all()
        en_route = sum(1 for v in vehicles if v.status == "EN_ROUTE")
        unsafe_zones = [z.name for z in zones if not z.is_safe]

        fallback_text = (
            f"SITUATION REPORT: Monitoring {len(zones)} disaster zones ({len(unsafe_zones)} unsafe: "
            f"{', '.join(unsafe_zones) or 'none'}). Active alerts: {len(alerts)}. "
            f"Fleet readiness: {en_route}/{len(vehicles)} vehicles currently en route. "
            f"Active relief requests in pipeline: {len(open_reqs)}. "
            f"Priority focus remains trauma/medical kits and potable water along safe highland corridors."
        )
        prompt = (
            f"Write a concise 3-sentence emergency logistics situation report based on: "
            f"zones={len(zones)}, unsafe={unsafe_zones}, active_alerts={len(alerts)}, "
            f"vehicles_en_route={en_route}/{len(vehicles)}, open_requests={len(open_reqs)}."
        )
        text, mode = llm_service.generate_text(prompt, fallback_text)
        self.latest_report = {
            "summary": text,
            "mode": mode,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "metrics": {
                "zones": len(zones),
                "unsafe_zones": len(unsafe_zones),
                "active_alerts": len(alerts),
                "en_route_vehicles": en_route,
                "open_requests": len(open_reqs),
            },
        }
        return self.latest_report

    def run_cycle(self, db: Session) -> dict[str, Any]:
        if not self.enabled:
            return {"skipped": True}
        if not self._cycle_lock.acquire(blocking=False):
            return {"skipped": True, "reason": "Cycle already in progress"}
        self.status = "running"
        try:
            wx_res = self.weather_sentinel.run(db)
            fl_res = self.fleet_tracker.run(db)
            inv_res = self.inventory_scout.run(db)
            ord_res = self.order_coordinator.run(db, route_planner=self.route_planner)
            reroutes = self.check_in_transit_reroutes(db)
            report = self.generate_situation_report(db)

            reasoning = (
                f"Full swarm cycle complete: Weather({len(wx_res.get('zones', []))} zones), "
                f"Fleet({fl_res.get('moved', 0)} moved), Orders({len(ord_res.get('created_orders', []))} staged), "
                f"Interventions({len(reroutes)})."
            )
            record_agent_event(db, self.name, "Swarm cycle completed", reasoning, "INFO")
            db.commit()
            self.log(reasoning)
            self.last_run = datetime.now(timezone.utc)
            self.status = "idle"
            self.last_error = None
            return {
                "weather": wx_res,
                "fleet": fl_res,
                "inventory": inv_res,
                "orders": ord_res,
                "interventions": reroutes,
                "report": report,
            }
        except Exception as exc:
            db.rollback()
            self.status = "error"
            self.last_error = str(exc)
            self.log(f"Cycle error: {exc}")
            return {"error": str(exc)}
        finally:
            self._cycle_lock.release()


orchestrator = Orchestrator()
