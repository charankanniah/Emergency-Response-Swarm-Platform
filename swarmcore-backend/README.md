# SwarmCore API (`swarmcore-backend`)

FastAPI + SQLAlchemy 2 + Alembic backend for the ReliefGrid disaster logistics swarm.

## Local Setup

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env   # or cp .env.example .env
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

## Tests

```bash
pytest -v
```

## Environment Variables

See `.env.example` for all supported variables (`DATABASE_URL`, `SECRET_KEY`, `FRONTEND_URL`, `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `SIMULATE_FLEET`, `AGENT_INTERVAL_SECONDS`, `DEFAULT_CENTER_LAT`, `DEFAULT_CENTER_LON`, `SEED_ON_STARTUP`).
