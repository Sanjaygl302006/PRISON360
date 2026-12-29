# PRISON360 — Environment Configuration (`ENVIRONMENT_CONFIGURATION.md`)

See [.env.example](file:///.env.example) for the full template.

| Variable | Purpose | Production Requirement |
| --- | --- | --- |
| `APP_ENV` / `APP_DEBUG` | Runtime mode | `production` / `false` |
| `SECRET_KEY` | JWT HS256 signing key | Strong random 48+ byte secret |
| `DATABASE_URL` | SQLAlchemy DB URI | PostgreSQL `postgresql+psycopg2://...` |
| `CORS_ORIGINS` | Allowed browser origins | Exact HTTPS origin(s) |
| `LOCAL_STORAGE_PATH` | Protected evidence vault | Persistent non-public volume |
| `ASR_PROVIDER` | `auto`, `faster_whisper`, `unavailable` | `faster_whisper` for 100% offline |
| `WHISPER_MODEL_SIZE` / `MODEL_DIR` | Whisper model & local cache dir | Cached offline model path |
| `NEXT_PUBLIC_API_BASE_URL` / `NEXT_PUBLIC_WS_BASE_URL` | Frontend API & WS URLs | Match public HTTPS/WSS origin |
