# Tech Stack

> This project is in early POC stage. Update this file as the stack is established.

## Current State

Backend scaffolding is underway. Stack is now decided and locked.

## Stack

- **Language**: Python 3.11
- **Framework**: FastAPI + Uvicorn
- **Market Data**: Massive REST API (Polygon.io-compatible) via `POLYGON_TOKEN` env var
- **Frontend**: React 18 + Vite + AWS Cloudscape Design System (`@cloudscape-design/components`)
- **Database**: File-based JSON cache (`.cache/`) — no DB in POC
- **Infrastructure**: Local dev; Docker-ready

## Key Dependencies (backend)

| Package | Version | Purpose |
|---|---|---|
| fastapi | 0.111.0 | HTTP framework |
| uvicorn | 0.29.0 | ASGI server |
| httpx | 0.27.0 | Async HTTP client |
| pandas | 2.2.2 | Bar data + indicator math |
| numpy | 1.26.4 | Numerical ops |
| pydantic-settings | 2.2.1 | Config + env vars |
| tenacity | 8.3.0 | Retry / backoff |
| cachetools | 5.3.3 | In-memory TTL cache |
| pytz | 2024.1 | US Eastern time handling |

## Common Commands

```bash
# Backend — install dependencies
cd backend && pip install -r requirements.txt

# Backend — run development server
cd backend && uvicorn main:app --reload --port 8000

# Frontend — install dependencies
cd frontend && npm install

# Frontend — run development server (do NOT run via Kiro — start manually)
cd frontend && npm run dev

# Frontend — production build
cd frontend && npm run build
```

## Conventions

- Pin dependency versions to avoid drift
- Keep secrets out of source control — use `.env` files (gitignored) or a secrets manager
- Document any external API keys or credentials required in a `SETUP.md` or similar onboarding doc
