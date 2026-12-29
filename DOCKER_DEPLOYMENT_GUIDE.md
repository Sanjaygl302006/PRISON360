# PRISON360 — Docker Deployment Guide (`DOCKER_DEPLOYMENT_GUIDE.md`)

- **Files**: [backend/Dockerfile](file:///backend/Dockerfile), [frontend/Dockerfile](file:///frontend/Dockerfile), [docker-compose.yml](file:///docker-compose.yml), [docker-compose.dev.yml](file:///docker-compose.dev.yml), [deploy/nginx/prison360.conf](file:///deploy/nginx/prison360.conf).
- **Non-Root Execution**: Both `backend` (`prison360`, UID `10001`) and `frontend` (`nextjs`, UID `10001`) run as non-root users.
- **Database Isolation**: `postgres` has no public host port in `docker-compose.yml`; use `docker compose -f docker-compose.yml -f docker-compose.dev.yml up` only for local development.
- **Validation**:
```bash
docker compose config
```
