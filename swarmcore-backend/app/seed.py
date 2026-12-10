from datetime import datetime, timedelta, timezone
import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    AgentEvent,
    Alert,
    DispatchOrder,
    DispatchOrderItem,
    InventoryItem,
    Notification,
    ReliefRequest,
    RouteRecord,
    User,
    Vehicle,
    Warehouse,
    Zone,
)

settings = get_settings()


def seed_database(db: Session) -> dict[str, int]:
    """Idempotently seed 1 disaster region, 4 zones, 3 warehouses, 8 vehicles, 15 inventory lines, 10 requests, 2 active alerts."""
    if db.scalar(select(User.id).limit(1)) is not None:
        return {"seeded": 0}

    lat0 = settings.DEFAULT_CENTER_LAT
    lon0 = settings.DEFAULT_CENTER_LON
    now = datetime.now(timezone.utc)

    # 1. Users (4 demo accounts + extra driver)
    users_data = [
        ("admin@demo.com", "Aria Vance (Admin)", "ADMIN", "+91-90000-10001"),
        ("coord@demo.com", "Marcus Chen (Coordinator)", "COORDINATOR", "+91-90000-10002"),
        ("driver@demo.com", "Elena Rostova (Driver)", "DRIVER", "+91-90000-10003"),
        ("requester@demo.com", "Priya Nair (Field Requester)", "REQUESTER", "+91-90000-10004"),
        ("driver2@demo.com", "Samir Patel (Boat Driver)", "DRIVER", "+91-90000-10005"),
    ]
    users: dict[str, User] = {}
    pw_hash = hash_password("Demo@1234")
    for email, name, role, phone in users_data:
        u = User(email=email, full_name=name, password_hash=pw_hash, role=role, phone=phone, is_active=True)
        db.add(u)
        users[email] = u
    db.flush()

    # 2. Disaster Region + 4 Zones
    region = "Bay Coastal Cyclone Sector"
    zones_spec = [
        ("North Harbor Floodplain", lat0 + 0.045, lon0 + 0.028, 3.2, 74, False, "Heavy rainfall 18mm/h, gusts 58 km/h"),
        ("Central Civic Corridor", lat0 + 0.004, lon0 - 0.012, 3.5, 22, True, "Light rain 2mm/h, gusts 21 km/h"),
        ("South Delta Lowlands", lat0 - 0.052, lon0 + 0.018, 3.8, 56, True, "Moderate squalls, gusts 44 km/h"),
        ("West Ridge Highlands", lat0 + 0.012, lon0 - 0.068, 4.0, 14, True, "Overcast, safe transit corridor"),
    ]
    zones: list[Zone] = []
    for name, zlat, zlon, rad, score, safe, summary in zones_spec:
        z = Zone(
            name=name,
            region_name=region,
            center_lat=round(zlat, 5),
            center_lon=round(zlon, 5),
            radius_km=rad,
            hazard_score=score,
            is_safe=safe,
            weather_summary=summary,
            last_weather_json=json.dumps({"rain_mm": 18 if not safe else 2, "wind_gusts_kmh": 58 if not safe else 21}),
            last_weather_check=now,
        )
        db.add(z)
        zones.append(z)
    db.flush()

    # 3. 2 Active Alerts
    db.add_all([
        Alert(
            zone_id=zones[0].id,
            title="Flash Flood & Storm Surge Warning - North Harbor",
            severity="CRITICAL",
            category="FLOOD",
            message="Storm surge and localized flooding detected. Zone marked unsafe for standard trucks; use boat/drone or western bypass.",
            is_active=True,
        ),
        Alert(
            zone_id=zones[2].id,
            title="High Wind Gust Advisory - South Delta",
            severity="HIGH",
            category="WEATHER",
            message="Sustained gusts up to 44 km/h along coastal causeways. UAV flights cautioned; heavy trucks permitted.",
            is_active=True,
        ),
    ])

    # 4. 3 Warehouses
    wh_spec = [
        ("West Ridge Central Hub", "WH-WEST", lat0 + 0.014, lon0 - 0.062, "Sector 4 Relief Depot, West Ridge", 15000),
        ("Central Civic Staging", "WH-CENT", lat0 + 0.002, lon0 - 0.008, "Civic Stadium Logistics Yard", 12000),
        ("South Perimeter Cache", "WH-SOUTH", lat0 - 0.036, lon0 - 0.025, "Southern Ring Road Warehouse", 9000),
    ]
    warehouses: list[Warehouse] = []
    for name, code, wlat, wlon, addr, cap in wh_spec:
        w = Warehouse(name=name, code=code, lat=round(wlat, 5), lon=round(wlon, 5), address=addr, capacity_units=cap)
        db.add(w)
        warehouses.append(w)
    db.flush()

    # 5. 15 Inventory lines across the 3 warehouses
    inv_spec = [
        (warehouses[0], "water", "Potable Water Jerrycans (20L)", 850, "cans", 150, "2027-06-30", 1),
        (warehouses[0], "food", "Ready-to-Eat Meal Packs", 1400, "packs", 250, "2027-03-15", 1),
        (warehouses[0], "medicine", "Trauma & Antibiotic Kits", 240, "kits", 60, "2027-01-20", 1),
        (warehouses[0], "blankets", "Thermal Emergency Blankets", 600, "units", 120, None, 2),
        (warehouses[0], "fuel", "Generator Diesel Drums", 95, "drums", 30, None, 2),
        (warehouses[1], "water", "Bottled Water Cases (12L)", 420, "cases", 150, "2027-08-01", 1),
        (warehouses[1], "medical kits", "First-Aid Field Kits", 45, "kits", 50, "2026-12-31", 1),  # low stock!
        (warehouses[1], "food", "High-Energy Biscuits", 580, "boxes", 120, "2027-04-10", 2),
        (warehouses[1], "tents", "4-Person Relief Tents", 110, "tents", 30, None, 2),
        (warehouses[1], "fuel", "Petrol Canisters (20L)", 35, "cans", 40, None, 2),  # low stock!
        (warehouses[2], "water", "Water Purification Tablets", 920, "packs", 200, "2028-01-01", 1),
        (warehouses[2], "medicine", "Oral Rehydration & Insulin Coolers", 80, "kits", 40, "2027-02-15", 1),
        (warehouses[2], "blankets", "Woolen Relief Blankets", 310, "units", 80, None, 3),
        (warehouses[2], "tents", "Family Shelter Tarps", 28, "tarps", 35, None, 2),  # low stock!
        (warehouses[2], "medical kits", "Pediatric Emergency Kits", 130, "kits", 40, "2027-05-20", 1),
    ]
    for wh, cat, name, qty, unit, thresh, exp, prio in inv_spec:
        db.add(InventoryItem(
            warehouse_id=wh.id, category=cat, name=name, quantity=qty,
            unit=unit, min_threshold=thresh, expiry_date=exp, priority=prio
        ))

    # 6. 8 Vehicles (2 EN_ROUTE with pre-built GeoJSON routes so map moves immediately!)
    route_coords_1 = [
        [round(warehouses[1].lon, 5), round(warehouses[1].lat, 5)],
        [round(lon0 - 0.002, 5), round(lat0 - 0.008, 5)],
        [round(lon0 + 0.006, 5), round(lat0 - 0.018, 5)],
        [round(lon0 + 0.015, 5), round(lat0 - 0.028, 5)],
    ]
    route_coords_2 = [
        [round(warehouses[0].lon, 5), round(warehouses[0].lat, 5)],
        [round(lon0 - 0.045, 5), round(lat0 + 0.010, 5)],
        [round(lon0 - 0.025, 5), round(lat0 + 0.006, 5)],
        [round(lon0 - 0.010, 5), round(lat0 + 0.003, 5)],
    ]
    route_geo_1 = json.dumps({"type": "LineString", "coordinates": route_coords_1})
    route_geo_2 = json.dumps({"type": "LineString", "coordinates": route_coords_2})

    driver1_id = users["driver@demo.com"].id
    driver2_id = users["driver2@demo.com"].id

    veh_spec = [
        ("RG-TRUCK-01", "truck", driver1_id, 3000.0, 1200.0, route_coords_1[1][1], route_coords_1[1][0], 42.0, 135.0, "EN_ROUTE", route_geo_1, 0.35),
        ("RG-VAN-02", "van", driver2_id, 1400.0, 650.0, route_coords_2[1][1], route_coords_2[1][0], 38.0, 95.0, "EN_ROUTE", route_geo_2, 0.30),
        ("RG-TRUCK-03", "truck", driver1_id, 3500.0, 0.0, warehouses[0].lat, warehouses[0].lon, 0.0, 0.0, "IDLE", "", 0.0),
        ("RG-BOAT-04", "boat", driver2_id, 1800.0, 0.0, lat0 + 0.025, lon0 + 0.022, 0.0, 0.0, "IDLE", "", 0.0),
        ("RG-DRONE-05", "drone", None, 120.0, 0.0, warehouses[1].lat, warehouses[1].lon, 0.0, 0.0, "IDLE", "", 0.0),
        ("RG-VAN-06", "van", None, 1500.0, 300.0, warehouses[2].lat, warehouses[2].lon, 0.0, 0.0, "LOADING", "", 0.0),
        ("RG-TRUCK-07", "truck", None, 4000.0, 0.0, warehouses[0].lat + 0.003, warehouses[0].lon - 0.002, 0.0, 0.0, "IDLE", "", 0.0),
        ("RG-BOAT-08", "boat", None, 1600.0, 0.0, lat0 - 0.040, lon0 + 0.015, 0.0, 0.0, "OFFLINE", "", 0.0),
    ]
    vehicles: list[Vehicle] = []
    for cs, vtype, did, cap, load, vlat, vlon, spd, hdg, st, rgeo, rprog in veh_spec:
        v = Vehicle(
            callsign=cs, vehicle_type=vtype, driver_id=did, capacity_kg=cap, current_load_kg=load,
            lat=round(vlat, 5), lon=round(vlon, 5), speed_kmh=spd, heading=hdg, status=st,
            current_route_geojson=rgeo, route_progress=rprog,
            last_ping=now - timedelta(minutes=15) if st == "OFFLINE" else now,
        )
        db.add(v)
        vehicles.append(v)
    db.flush()

    # 7. 10 Relief Requests (mix of IN_TRANSIT, APPROVED, and PENDING for live swarm + demo flows)
    req_id_user = users["requester@demo.com"].id
    req_spec = [
        (zones[2].id, "water", "Potable Water Jerrycans (20L)", 80, "cans", 320, "CRITICAL", "IN_TRANSIT", lat0 - 0.028, lon0 + 0.015, "South Shelter Camp A", "Main water line ruptured"),
        (zones[1].id, "medicine", "Trauma & Antibiotic Kits", 30, "kits", 140, "CRITICAL", "IN_TRANSIT", lat0 + 0.003, lon0 - 0.010, "Central General Clinic", "Post-storm triage unit"),
        (zones[0].id, "medical kits", "First-Aid Field Kits", 25, "kits", 110, "CRITICAL", "PENDING", lat0 + 0.036, lon0 + 0.022, "North Harbor Pier Clinic", "Flooded road access; boat/bypass needed"),
        (zones[2].id, "food", "Ready-to-Eat Meal Packs", 200, "packs", 400, "HIGH", "PENDING", lat0 - 0.044, lon0 + 0.012, "Delta School Shelter", "400 evacuees arrived overnight"),
        (zones[1].id, "water", "Bottled Water Cases (12L)", 90, "cases", 210, "HIGH", "PENDING", lat0 - 0.006, lon0 - 0.018, "Civic Community Hall", "Drinking water depleted"),
        (zones[3].id, "blankets", "Thermal Emergency Blankets", 120, "units", 120, "MEDIUM", "PENDING", lat0 + 0.016, lon0 - 0.055, "West Ridge Relief Camp", "Night temperature drop"),
        (zones[2].id, "tents", "4-Person Relief Tents", 24, "tents", 96, "HIGH", "APPROVED", lat0 - 0.038, lon0 + 0.005, "Lowlands Temporary Camp", "Roof damage across 24 homes"),
        (zones[1].id, "fuel", "Generator Diesel Drums", 15, "drums", 500, "HIGH", "PENDING", lat0 + 0.008, lon0 - 0.020, "Central Pumping Station", "Backup power low"),
        (zones[3].id, "food", "High-Energy Biscuits", 100, "boxes", 180, "MEDIUM", "DELIVERED", lat0 + 0.010, lon0 - 0.048, "West Ridge Primary School", "Delivered by RG-VAN-02 earlier"),
        (zones[2].id, "water", "Water Purification Tablets", 150, "packs", 300, "HIGH", "PENDING", lat0 - 0.048, lon0 + 0.020, "Coastal Village Post", "Well contamination reported"),
    ]
    reqs: list[ReliefRequest] = []
    for zid, cat, name, qty, unit, ppl, urg, st, rlat, rlon, addr, notes in req_spec:
        r = ReliefRequest(
            requester_id=req_id_user, zone_id=zid, item_category=cat, item_name=name,
            quantity=qty, unit=unit, people_affected=ppl, urgency=urg, status=st,
            lat=round(rlat, 5), lon=round(rlon, 5), address_label=addr, notes=notes,
        )
        db.add(r)
        reqs.append(r)
    db.flush()

    # 8. Initial Route Records & Dispatch Orders (matching EN_ROUTE vehicles + 1 PENDING for coordinator)
    rr1 = RouteRecord(
        origin_lat=warehouses[1].lat, origin_lon=warehouses[1].lon,
        dest_lat=reqs[0].lat, dest_lon=reqs[0].lon,
        distance_km=4.8, duration_minutes=14.0, risk_score=24, is_safe=True,
        reason="Selected primary civic-south corridor avoiding North Harbor storm surge.",
        geojson=route_geo_1, alternatives_json="[]",
    )
    rr2 = RouteRecord(
        origin_lat=warehouses[0].lat, origin_lon=warehouses[0].lon,
        dest_lat=reqs[1].lat, dest_lon=reqs[1].lon,
        distance_km=6.2, duration_minutes=16.0, risk_score=14, is_safe=True,
        reason="Low-risk highland arterial road from West Ridge Central Hub.",
        geojson=route_geo_2, alternatives_json="[]",
    )
    db.add_all([rr1, rr2])
    db.flush()

    o1 = DispatchOrder(
        order_code="ORD-1001", warehouse_id=warehouses[1].id, vehicle_id=vehicles[0].id,
        driver_id=driver1_id, route_id=rr1.id, status="IN_TRANSIT", priority_score=96.0,
        eta_minutes=14.0, risk_score=24,
        agent_reasoning="Critical water shortage for 320 people at South Shelter Camp A; assigned RG-TRUCK-01 via safe corridor.",
    )
    o2 = DispatchOrder(
        order_code="ORD-1002", warehouse_id=warehouses[0].id, vehicle_id=vehicles[1].id,
        driver_id=driver2_id, route_id=rr2.id, status="IN_TRANSIT", priority_score=92.0,
        eta_minutes=16.0, risk_score=14,
        agent_reasoning="Urgent trauma kits dispatched from WH-WEST to Central General Clinic using RG-VAN-02.",
    )
    o3 = DispatchOrder(
        order_code="ORD-1003", warehouse_id=warehouses[1].id, vehicle_id=vehicles[2].id,
        driver_id=driver1_id, route_id=None, status="PENDING", priority_score=84.0,
        eta_minutes=22.0, risk_score=31,
        agent_reasoning="Staged shelter tents for Lowlands Temporary Camp awaiting coordinator approval.",
    )
    db.add_all([o1, o2, o3])
    db.flush()

    db.add_all([
        DispatchOrderItem(order_id=o1.id, request_id=reqs[0].id, item_category=reqs[0].item_category, item_name=reqs[0].item_name, quantity=reqs[0].quantity, unit=reqs[0].unit),
        DispatchOrderItem(order_id=o2.id, request_id=reqs[1].id, item_category=reqs[1].item_category, item_name=reqs[1].item_name, quantity=reqs[1].quantity, unit=reqs[1].unit),
        DispatchOrderItem(order_id=o3.id, request_id=reqs[6].id, item_category=reqs[6].item_category, item_name=reqs[6].item_name, quantity=reqs[6].quantity, unit=reqs[6].unit),
    ])

    # 9. Initial Agent Events & Notifications
    db.add_all([
        AgentEvent(
            agent_name="WeatherSentinel",
            level="WARN",
            action="Zone hazard assessment",
            reasoning="North Harbor Floodplain hazard score reached 74/100 (rainfall 18mm/h, gusts 58 km/h); marked unsafe for standard road transit.",
            payload_json=json.dumps({"zone": "North Harbor Floodplain", "score": 74}),
        ),
        AgentEvent(
            agent_name="OrderCoordinator",
            level="INFO",
            action="Dispatched critical relief",
            reasoning="Prioritized ORD-1001 (water, 320 affected) and ORD-1002 (trauma kits, 140 affected) from nearest stocked depots.",
            payload_json=json.dumps({"orders": ["ORD-1001", "ORD-1002"]}),
        ),
        Notification(
            role_target="COORDINATOR",
            title="ORD-1003 Awaiting Approval",
            message="Order Coordinator staged 24 relief tents for Lowlands Temporary Camp. Review and approve dispatch.",
            severity="HIGH",
            link="/orders",
        ),
        Notification(
            user_id=driver1_id,
            role_target="DRIVER",
            title="Active Trip ORD-1001",
            message="RG-TRUCK-01 en route to South Shelter Camp A with 80 water jerrycans.",
            severity="INFO",
            link="/driver",
        ),
    ])

    db.commit()
    return {"seeded": 1}


if __name__ == "__main__":
    with SessionLocal() as session:
        result = seed_database(session)
        print(f"Seed complete: {result}")
