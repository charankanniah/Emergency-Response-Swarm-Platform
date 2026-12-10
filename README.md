# ReliefGrid & SwarmCore API

**Autonomous Emergency Response & Supply Chain Logistics Swarm** — coordinating essential disaster relief supplies across flood, cyclone, and earthquake sectors using six explainable AI agents.

## Architecture

```mermaid
flowchart LR
    User["Field Requester / Coordinator / Driver / Admin"] -->|HTTPS + SSE| FE["ReliefGrid Frontend (React 18 + Vite + Leaflet)"]
    FE -->|REST + SSE /api/v1/stream| API["SwarmCore API (FastAPI + APScheduler)"]
    API --> DB[("SQLite Dev / PostgreSQL Prod")]
    API -->|Weather Telemetry| OM["Open-Meteo API (No Key)"]
    API -->|Road Routing| OSRM["OSRM Public Router + Haversine Fallback"]
    API -->|Optional Geocode| NOM["Nominatim OSM"]
    API -->|Optional LLM| LLM["services/llm.py (rules default | gemini | anthropic)"]
```

## Applications

1. **`/reliefgrid-frontend` ("ReliefGrid")**: React 18, Vite, TypeScript, Tailwind CSS, Leaflet, Recharts, TanStack Query, Zustand.
2. **`/swarmcore-backend` ("SwarmCore API")**: Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2, Alembic, JWT (`bcrypt`), APScheduler, SSE.

## Demo Accounts (Password: `Demo@1234`)

| Role | Email | Primary Workspace |
| :--- | :--- | :--- |
| `ADMIN` | `admin@demo.com` | `/dashboard` & `/users` |
| `COORDINATOR` | `coord@demo.com` | `/dashboard`, `/orders`, `/routes` |
| `DRIVER` | `driver@demo.com` | `/driver` (Mobile Console) |
| `REQUESTER` | `requester@demo.com` | `/requests` |

---

## Local Quick Start

### 1. Start SwarmCore API (`/swarmcore-backend`)
```bash
cd swarmcore-backend
python -m venv .venv
# Windows: .\.venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```
- API root: `http://127.0.0.1:8000/`
- Swagger docs: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/api/v1/health`

### 2. Start ReliefGrid Frontend (`/reliefgrid-frontend`)
```bash
cd reliefgrid-frontend
npm install
npm run dev
```
- App URL: `http://localhost:5173`

### 3. Docker Compose (Backend + Postgres)
```bash
docker compose up --build
```

---

## Cloud Deployment Guide (Free Tier)

1. **Database (Neon or Supabase)**:
   - Create a free PostgreSQL database and copy its connection string (`DATABASE_URL`).
2. **Backend on Render (`swarmcore-backend`)**:
   - Create a Web Service pointing to this repo with **Root Directory**: `swarmcore-backend`.
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/api/v1/health`
   - Set environment variables: `DATABASE_URL`, `SECRET_KEY`, `LLM_PROVIDER=rules`, `SIMULATE_FLEET=true`, `SEED_ON_STARTUP=true`.
3. **Frontend on Vercel (`reliefgrid-frontend`)**:
   - Import the repo in Vercel with **Root Directory**: `reliefgrid-frontend`.
   - **Build Command**: `npm run build`, **Output Directory**: `dist`.
   - Set `VITE_API_BASE_URL` = your Render backend URL (e.g. `https://swarmcore-api.onrender.com`).
4. **Wire CORS**:
   - Copy your Vercel deployment URL (e.g. `https://reliefgrid.vercel.app`).
   - On Render, set `FRONTEND_URL` to that exact Vercel URL (no trailing slash) and redeploy.

---

## Troubleshooting

- **CORS Errors**: Verify `FRONTEND_URL` on Render matches the exact browser origin (`https://your-app.vercel.app`, no trailing slash). For local dev, both `http://localhost:5173` and `http://127.0.0.1:5173` are permitted automatically when `FRONTEND_URL=http://localhost:5173`.
- **Free-Tier Cold Starts (30–60 s)**: Render free instances spin down after inactivity. The first request after idle may take 30–60 seconds while the container boots and seeds. Reload once if the initial health check times out.
- **SSE Behind Proxies**: SwarmCore sends `X-Accel-Buffering: no`, `Cache-Control: no-cache`, and a `: heartbeat` comment every 20 seconds on `/api/v1/stream` to prevent reverse proxies from closing idle EventSource connections. If an upstream proxy buffers SSE, the UI displays `Reconnecting` and automatically retries.
- **`postgres://` vs `postgresql://`**: Some providers (Heroku/older Neon strings) issue `postgres://...` URLs which SQLAlchemy 2 rejects. `app/config.py` automatically normalizes `postgres://` and `postgresql://` to `postgresql+psycopg://` at startup.
