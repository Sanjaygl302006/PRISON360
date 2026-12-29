# PRISON360 — Production Deployment Guide (`PRODUCTION_DEPLOYMENT_GUIDE.md`)

## 1. Architecture Overview
- **Reverse Proxy (Nginx)**: Terminates HTTPS (`443`), redirects HTTP (`80`), forwards `/api/` and `/api/v1/ws/` (WebSocket upgrade) to FastAPI (`127.0.0.1:8000`), and `/` to Next.js (`127.0.0.1:3000`).
- **Frontend (Next.js 15)**: Serves the PRISON360 UI on port `3000`.
- **Backend (FastAPI + Uvicorn)**: Serves REST + WebSocket APIs on port `8000`, runs `faster-whisper` ASR and contextual classification.
- **Database (PostgreSQL 16)**: Internal-only container/service (`5432` not exposed publicly in `docker-compose.yml`).
- **Persistent Storage**: Separate volumes for `pgdata`, `evidence_vault`, and `whisper_models`.

## 2. Production Startup Commands
### Linux / Docker Compose
```bash
cp .env.example .env
# Edit .env with strong SECRET_KEY, POSTGRES_PASSWORD, and CORS_ORIGINS
docker compose up -d --build
docker compose exec backend alembic upgrade heads
```
### Windows PowerShell (Local Services)
```powershell
# Backend
cd "C:\Users\Sanjay G L\Music\PRISON360\backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers

# Frontend
cd "C:\Users\Sanjay G L\Music\PRISON360\frontend"
npm run build
npm run start -- -H 127.0.0.1 -p 3000
```
