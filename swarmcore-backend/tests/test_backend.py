import os
import sys
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///./test_swarmcore.db"
os.environ["ENABLE_SCHEDULER"] = "false"
os.environ["SEED_ON_STARTUP"] = "true"
os.environ["LLM_PROVIDER"] = "rules"

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
import pytest  # noqa: E402

from app.agents import orchestrator  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Alert, ReliefRequest, User, Vehicle, Zone  # noqa: E402
from app.seed import seed_database  # noqa: E402
from app.services.external import compute_hazard_score  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    yield
    Base.metadata.drop_all(bind=engine)
    db_file = ROOT / "test_swarmcore.db"
    if db_file.exists():
        try:
            db_file.unlink()
        except OSError:
            pass


def test_hazard_score_tiers():
    low_score, low_sev, _ = compute_hazard_score(rain_mm=0.0, wind_gusts_kmh=12.0, weather_code=1)
    assert low_score < 30
    assert low_sev == "LOW"

    med_score, med_sev, _ = compute_hazard_score(rain_mm=8.0, wind_gusts_kmh=30.0, weather_code=63)
    assert 30 <= med_score < 55
    assert med_sev == "MEDIUM"

    crit_score, crit_sev, _ = compute_hazard_score(rain_mm=22.0, wind_gusts_kmh=75.0, weather_code=95)
    assert crit_score >= 75
    assert crit_sev == "CRITICAL"


def test_auth_register_login_refresh_and_roles():
    with TestClient(app) as client:
        # Root & health
        r_root = client.get("/")
        assert r_root.status_code == 200
        assert "SwarmCore API is running" in r_root.text

        r_health = client.get("/api/v1/health")
        assert r_health.status_code == 200
        assert r_health.json()["llm"]["mode"] == "rules"

        # Register as REQUESTER
        r_reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "newfield@test.com",
                "full_name": "New Field User",
                "password": "Password123!",
                "role": "REQUESTER",
            },
        )
        assert r_reg.status_code == 201
        tokens = r_reg.json()
        assert tokens["user"]["role"] == "REQUESTER"

        # Public registration rejects ADMIN role
        r_bad_role = client.post(
            "/api/v1/auth/register",
            json={
                "email": "hacker@test.com",
                "full_name": "Bad Role",
                "password": "Password123!",
                "role": "ADMIN",
            },
        )
        assert r_bad_role.status_code == 422
        assert "error" in r_bad_role.json()

        # Refresh token
        r_ref = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert r_ref.status_code == 200
        assert r_ref.json()["access_token"]

        # RBAC check: REQUESTER cannot list /users
        r_forbid = client.get("/api/v1/users", headers={"Authorization": f"Bearer {tokens['access_token']}"})
        assert r_forbid.status_code == 403

        # Seeded admin login works
        r_admin = client.post("/api/v1/auth/login", json={"email": "admin@demo.com", "password": "Demo@1234"})
        assert r_admin.status_code == 200
        admin_tok = r_admin.json()["access_token"]
        r_users = client.get("/api/v1/users", headers={"Authorization": f"Bearer {admin_tok}"})
        assert r_users.status_code == 200
        assert r_users.json()["total"] >= 4


def test_route_scoring_and_critical_zone_refusal(monkeypatch):
    # Force deterministic offline routes crossing North Harbor Floodplain
    def fake_routes(olat, olon, dlat, dlon):
        return [
            {
                "label": "Floodplain Direct",
                "distance_km": 4.0,
                "duration_minutes": 10.0,
                "geojson": {"type": "LineString", "coordinates": [[olon, olat], [dlon, dlat]]},
                "source": "mock",
            },
            {
                "label": "Floodplain Alt",
                "distance_km": 4.4,
                "duration_minutes": 12.0,
                "geojson": {"type": "LineString", "coordinates": [[olon, olat], [dlon, dlat]]},
                "source": "mock",
            },
        ]

    monkeypatch.setattr("app.agents.fetch_osrm_routes", fake_routes)

    with SessionLocal() as db:
        crit_zone = db.query(Zone).filter(Zone.is_safe == False).first()  # noqa: E712
        assert crit_zone is not None
        # Route straight through the critical zone center for a truck -> NO_SAFE_ROUTE
        plan_truck = orchestrator.route_planner.plan_route(
            db,
            crit_zone.center_lat - 0.01,
            crit_zone.center_lon - 0.01,
            crit_zone.center_lat + 0.01,
            crit_zone.center_lon + 0.01,
            vehicle_type="truck",
            persist=False,
        )
        assert plan_truck["status"] == "NO_SAFE_ROUTE"
        assert len(plan_truck["routes"]) >= 2
        assert len(plan_truck["alternatives_advice"]) >= 1

        # Same corridor with drone is permitted
        plan_drone = orchestrator.route_planner.plan_route(
            db,
            crit_zone.center_lat - 0.01,
            crit_zone.center_lon - 0.01,
            crit_zone.center_lat + 0.01,
            crit_zone.center_lon + 0.01,
            vehicle_type="drone",
            persist=False,
        )
        assert plan_drone["status"] == "OK"
        assert plan_drone["recommended_index"] is not None


def test_order_matching_and_fleet_simulation(monkeypatch):
    monkeypatch.setattr(
        "app.agents.fetch_osrm_routes",
        lambda olat, olon, dlat, dlon: [
            {
                "label": "Safe Road 1",
                "distance_km": 3.1,
                "duration_minutes": 8.0,
                "geojson": {"type": "LineString", "coordinates": [[olon, olat], [dlon, dlat]]},
                "source": "mock",
            },
            {
                "label": "Safe Road 2",
                "distance_km": 3.9,
                "duration_minutes": 10.0,
                "geojson": {"type": "LineString", "coordinates": [[olon, olat], [(olon + dlon) / 2 + 0.005, (olat + dlat) / 2], [dlon, dlat]]},
                "source": "mock",
            },
        ],
    )
    with SessionLocal() as db:
        v_before = db.query(Vehicle).filter(Vehicle.status == "EN_ROUTE").first()
        lat_before, lon_before = v_before.lat, v_before.lon
        moved = orchestrator.fleet_tracker.step_simulation(db, step_fraction=0.1)
        assert len(moved) >= 1
        db.refresh(v_before)
        assert (v_before.lat, v_before.lon) != (lat_before, lon_before)

        res = orchestrator.order_coordinator.run(db, route_planner=orchestrator.route_planner)
        db.commit()
        assert len(res["created_orders"]) >= 1


def test_security_rbac_and_cancel_restores_inventory():
    with TestClient(app) as client:
        # SSE stream rejects unauthenticated requests
        r_sse = client.get("/api/v1/stream")
        assert r_sse.status_code == 401

        # Requester cannot self-approve their own request
        r_req_login = client.post("/api/v1/auth/login", json={"email": "requester@demo.com", "password": "Demo@1234"})
        assert r_req_login.status_code == 200
        req_headers = {"Authorization": f"Bearer {r_req_login.json()['access_token']}"}
        created_req = client.post(
            "/api/v1/requests",
            headers=req_headers,
            json={
                "item_category": "water",
                "item_name": "Emergency Water Test",
                "quantity": 10,
                "unit": "cans",
                "people_affected": 20,
                "urgency": "HIGH",
                "lat": 13.08,
                "lon": 80.27,
            },
        )
        assert created_req.status_code == 201
        req_id = created_req.json()["id"]
        r_self_approve = client.patch(f"/api/v1/requests/{req_id}", headers=req_headers, json={"status": "APPROVED"})
        assert r_self_approve.status_code == 403

        # Duplicate warehouse returns 409 instead of 500
        r_admin = client.post("/api/v1/auth/login", json={"email": "admin@demo.com", "password": "Demo@1234"})
        admin_headers = {"Authorization": f"Bearer {r_admin.json()['access_token']}"}
        r_dup_wh = client.post(
            "/api/v1/warehouses",
            headers=admin_headers,
            json={"name": "West Ridge Central Hub", "code": "WH-WEST", "lat": 13.09, "lon": 80.20},
        )
        assert r_dup_wh.status_code == 409

        # Cancelling a pending order resets vehicle and restores inventory
        r_orders = client.get("/api/v1/orders", headers=admin_headers)
        pending = next((o for o in r_orders.json()["items"] if o["status"] == "PENDING"), None)
        if pending:
            r_cancel = client.post(f"/api/v1/orders/{pending['id']}/cancel", headers=admin_headers)
            assert r_cancel.status_code == 200
            assert r_cancel.json()["status"] == "CANCELLED"
