# My Learning Hub

A private, single-user, offline-first personal learning & productivity command centre built with **React + TypeScript + Tailwind CSS (PWA)**, **IndexedDB (Dexie.js)**, **FastAPI**, and **PostgreSQL**.

## Approved Design Baseline
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — Draft v1.5
- [DATABASE.md](docs/DATABASE.md) — Draft v1.5 (26 tables, composite ownership FKs, trigger-enforced sync & tombstones)
- [API_SPEC.md](docs/API_SPEC.md) — REST API contract
- [UI_SPEC.md](docs/UI_SPEC.md) — Dark theme UI/UX spec across all 13 modules
- [IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) — 6-phase roadmap
- [PROGRESS.md](docs/PROGRESS.md) — Live phase progress tracker

## Local Development

### Backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000
```
Health check: `http://localhost:8000/api/health`

### Frontend (React + Vite + Tailwind PWA)
```powershell
cd frontend
npm run dev
```
App URL: `http://localhost:5173`
