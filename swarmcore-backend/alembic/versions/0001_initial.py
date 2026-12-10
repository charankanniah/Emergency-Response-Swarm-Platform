"""Initial schema for SwarmCore API

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-10
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="REQUESTER"),
        sa.Column("phone", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("reset_token", sa.String(length=128), nullable=True),
        sa.Column("reset_token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"])
    op.create_index("ix_users_created_at", "users", ["created_at"])

    op.create_table(
        "zones",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("region_name", sa.String(length=120), nullable=False),
        sa.Column("center_lat", sa.Float(), nullable=False),
        sa.Column("center_lon", sa.Float(), nullable=False),
        sa.Column("radius_km", sa.Float(), nullable=False, server_default="5.0"),
        sa.Column("hazard_score", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("is_safe", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("weather_summary", sa.String(length=255), nullable=False, server_default="Clear conditions"),
        sa.Column("last_weather_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("last_weather_check", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_zones_lat_lon", "zones", ["center_lat", "center_lon"])

    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("zone_id", sa.Integer(), sa.ForeignKey("zones.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="MEDIUM"),
        sa.Column("category", sa.String(length=32), nullable=False, server_default="WEATHER"),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_alerts_zone_id", "alerts", ["zone_id"])
    op.create_index("ix_alerts_severity", "alerts", ["severity"])
    op.create_index("ix_alerts_is_active", "alerts", ["is_active"])
    op.create_index("ix_alerts_created_at", "alerts", ["created_at"])

    op.create_table(
        "vehicles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("callsign", sa.String(length=64), nullable=False),
        sa.Column("vehicle_type", sa.String(length=24), nullable=False, server_default="truck"),
        sa.Column("driver_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("capacity_kg", sa.Float(), nullable=False, server_default="2000.0"),
        sa.Column("current_load_kg", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("speed_kmh", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("heading", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="IDLE"),
        sa.Column("current_route_geojson", sa.Text(), nullable=False, server_default=""),
        sa.Column("route_progress", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("last_ping", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("callsign"),
    )
    op.create_index("ix_vehicles_driver_id", "vehicles", ["driver_id"])
    op.create_index("ix_vehicles_status", "vehicles", ["status"])
    op.create_index("ix_vehicles_last_ping", "vehicles", ["last_ping"])
    op.create_index("ix_vehicles_lat_lon", "vehicles", ["lat", "lon"])

    op.create_table(
        "vehicle_location_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("vehicle_id", sa.Integer(), sa.ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("speed_kmh", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_veh_hist_vehicle_id", "vehicle_location_history", ["vehicle_id"])
    op.create_index("ix_veh_hist_recorded_at", "vehicle_location_history", ["recorded_at"])
    op.create_index("ix_veh_hist_lat_lon", "vehicle_location_history", ["lat", "lon"])

    op.create_table(
        "warehouses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("capacity_units", sa.Integer(), nullable=False, server_default="10000"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_warehouses_lat_lon", "warehouses", ["lat", "lon"])

    op.create_table(
        "inventory_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("unit", sa.String(length=32), nullable=False, server_default="units"),
        sa.Column("min_threshold", sa.Float(), nullable=False, server_default="50.0"),
        sa.Column("expiry_date", sa.String(length=32), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_inventory_items_warehouse_id", "inventory_items", ["warehouse_id"])
    op.create_index("ix_inventory_items_category", "inventory_items", ["category"])
    op.create_index("ix_inventory_items_updated_at", "inventory_items", ["updated_at"])

    op.create_table(
        "relief_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("requester_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("zone_id", sa.Integer(), sa.ForeignKey("zones.id", ondelete="SET NULL"), nullable=True),
        sa.Column("item_category", sa.String(length=40), nullable=False),
        sa.Column("item_name", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False, server_default="units"),
        sa.Column("people_affected", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("urgency", sa.String(length=20), nullable=False, server_default="HIGH"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("address_label", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_relief_requests_requester_id", "relief_requests", ["requester_id"])
    op.create_index("ix_relief_requests_zone_id", "relief_requests", ["zone_id"])
    op.create_index("ix_relief_requests_item_category", "relief_requests", ["item_category"])
    op.create_index("ix_relief_requests_urgency", "relief_requests", ["urgency"])
    op.create_index("ix_relief_requests_status", "relief_requests", ["status"])
    op.create_index("ix_relief_requests_created_at", "relief_requests", ["created_at"])
    op.create_index("ix_requests_lat_lon", "relief_requests", ["lat", "lon"])

    op.create_table(
        "route_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("origin_lat", sa.Float(), nullable=False),
        sa.Column("origin_lon", sa.Float(), nullable=False),
        sa.Column("dest_lat", sa.Float(), nullable=False),
        sa.Column("dest_lon", sa.Float(), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("duration_minutes", sa.Float(), nullable=False),
        sa.Column("risk_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_safe", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("geojson", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("alternatives_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_route_records_created_at", "route_records", ["created_at"])
    op.create_index("ix_routes_origin_dest", "route_records", ["origin_lat", "origin_lon", "dest_lat", "dest_lon"])

    op.create_table(
        "dispatch_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_code", sa.String(length=32), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("vehicle_id", sa.Integer(), sa.ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("driver_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("route_id", sa.Integer(), sa.ForeignKey("route_records.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("priority_score", sa.Float(), nullable=False, server_default="50.0"),
        sa.Column("eta_minutes", sa.Float(), nullable=False, server_default="25.0"),
        sa.Column("risk_score", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("agent_reasoning", sa.Text(), nullable=False, server_default=""),
        sa.Column("failure_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("order_code"),
    )
    op.create_index("ix_dispatch_orders_warehouse_id", "dispatch_orders", ["warehouse_id"])
    op.create_index("ix_dispatch_orders_vehicle_id", "dispatch_orders", ["vehicle_id"])
    op.create_index("ix_dispatch_orders_driver_id", "dispatch_orders", ["driver_id"])
    op.create_index("ix_dispatch_orders_route_id", "dispatch_orders", ["route_id"])
    op.create_index("ix_dispatch_orders_status", "dispatch_orders", ["status"])
    op.create_index("ix_dispatch_orders_created_at", "dispatch_orders", ["created_at"])

    op.create_table(
        "dispatch_order_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("dispatch_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("relief_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_category", sa.String(length=40), nullable=False),
        sa.Column("item_name", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False, server_default="units"),
    )
    op.create_index("ix_dispatch_order_items_order_id", "dispatch_order_items", ["order_id"])
    op.create_index("ix_dispatch_order_items_request_id", "dispatch_order_items", ["request_id"])

    op.create_table(
        "agent_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("agent_name", sa.String(length=64), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False, server_default="INFO"),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("reasoning", sa.Text(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_events_agent_name", "agent_events", ["agent_name"])
    op.create_index("ix_agent_events_created_at", "agent_events", ["created_at"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("role_target", sa.String(length=32), nullable=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="INFO"),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("link", sa.String(length=160), nullable=False, server_default="/dashboard"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_role_target", "notifications", ["role_target"])
    op.create_index("ix_notifications_is_read", "notifications", ["is_read"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])


def downgrade() -> None:
    for table in [
        "notifications",
        "agent_events",
        "dispatch_order_items",
        "dispatch_orders",
        "route_records",
        "relief_requests",
        "inventory_items",
        "warehouses",
        "vehicle_location_history",
        "vehicles",
        "alerts",
        "zones",
        "users",
    ]:
        op.drop_table(table)
