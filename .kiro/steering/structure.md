# Project Structure

> This project is in early POC stage. Update this file as the structure evolves.

## Current Layout

```
POCkiroStackMarketProject/
├── .git/
├── .kiro/
│   └── steering/
│       ├── product.md
│       ├── tech.md
│       └── structure.md
├── backend/
│   ├── app/
│   │   ├── config.py          # All thresholds + settings (single source of truth)
│   │   ├── models.py          # Pydantic request/response schemas
│   │   ├── data_client.py     # Massive/Polygon API client (async, retry, cache)
│   │   ├── indicators.py      # All technical indicator math (SMA, EMA, ATR, RS, etc.)
│   │   ├── pipeline/
│   │   │   ├── universe.py    # Universe construction + liquidity filters
│   │   │   ├── filters.py     # Hard filters H1–H5 + Stage 2 classification
│   │   │   ├── patterns.py    # VCP, Flat Base, Darvas, Tight Flag detection
│   │   │   ├── scoring.py     # Composite score + final ranking score
│   │   │   ├── strategies.py  # Minervini, Stine, Elder Weekly confluence
│   │   │   ├── guardrails.py  # Extension/chase + entry/stop/target math
│   │   │   └── scanner.py     # Orchestrates the full pipeline
│   │   └── routers/
│   │       └── scan.py        # FastAPI route handlers
│   ├── main.py                # FastAPI app entry point
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/        # Cloudscape UI components
│   │   ├── pages/             # Page-level views
│   │   └── api/               # API client (fetch wrappers)
│   ├── package.json
│   └── vite.config.ts
├── initialprompt.md
└── README.md
```

## Conventions

- Mirror `src/` structure inside `tests/` for easy discoverability
- Keep business logic in `services/`, not in route handlers
- No secrets or credentials committed to the repo — use `.env` (gitignored)
- Update this file whenever significant structural changes are made
