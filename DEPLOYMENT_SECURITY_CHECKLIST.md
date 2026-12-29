# PRISON360 — Deployment Security Checklist (`DEPLOYMENT_SECURITY_CHECKLIST.md`)

- [x] `.env`, `backend/data/`, `models/`, and `*.db` excluded in `.gitignore`.
- [x] Non-root Docker users (`prison360`, `nextjs`) in `backend/Dockerfile` and `frontend/Dockerfile`.
- [x] PostgreSQL port `5432` not exposed publicly in `docker-compose.yml`.
- [x] HTTPS + HSTS + `X-Frame-Options: DENY` + `X-Content-Type-Options: nosniff` + WebSocket upgrade headers in `deploy/nginx/prison360.conf` (requires valid TLS certificates before activation).
- [x] Startup check warns if `APP_ENV=production` uses the placeholder `SECRET_KEY`.
- [x] Secret keys redacted in `/api/v1/admin/settings` and blocked on `PATCH`.
