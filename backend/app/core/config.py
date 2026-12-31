"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        protected_namespaces=("settings_",),
    )

    app_name: str = "Prison Voice & Video Intelligence"
    app_env: str = "production"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Security
    secret_key: str = Field(
        default="replace-with-strong-random-secret-key-before-deployment"
    )
    access_token_expire_minutes: int = 480
    jwt_algorithm: str = "HS256"

    # Database (PostgreSQL in production, SQLite fallback for local deployment)
    database_url: str = Field(
        default=f"sqlite:///{(BACKEND_ROOT / 'data' / 'prison360.db').as_posix()}"
    )

    # Storage
    storage_backend: str = "local"
    local_storage_path: str = str(BACKEND_ROOT / "data" / "evidence_vault")
    max_upload_size_mb: int = 100
    retention_days_default: int = 365

    # CORS
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # AI / Speech Recognition (Offline Multilingual Voice AI)
    asr_provider: str = "faster_whisper"  # faster_whisper | auto | unavailable
    whisper_model_size: str = "small"
    whisper_asr_model: Optional[str] = None  # e.g. large-v3-turbo (overrides whisper_model_size)
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    model_dir: Optional[str] = None
    vad_threshold: float = 0.5
    denoise_enabled: bool = False
    lid_confidence_floor: float = 0.55

    # Contextual Classifier & Alert Deduplication
    classifier_provider: str = "contextual_rules"
    auto_incident_min_confidence: float = 0.55
    auto_incident_min_priority: str = "MEDIUM"
    alert_dedup_window_seconds: float = 15.0

    # Live Audio
    live_audio_sample_rate: int = 16000
    live_audio_chunk_seconds: float = 3.0
    max_concurrent_live_sessions: int = 10

    # Semantic Intelligence Search (100% offline / controlled local init)
    semantic_search_enabled: bool = True
    embedding_model: str = "local-multilingual-dense-v1"
    embedding_device: str = "cpu"
    embedding_batch_size: int = 16
    embedding_max_length: int = 256
    embedding_storage_backend: str = "sqlalchemy"  # sqlalchemy | pgvector

    # Speaker Diarization (Anonymous recording-scoped labels only)
    diarization_enabled: bool = True
    diarization_model: str = "acoustic-agglomerative-v1"
    diarization_device: str = "cpu"
    diarization_batch_size: int = 8
    diarization_min_speakers: int = 1
    diarization_max_speakers: int = 4
    diarization_min_segment_duration: float = 0.5

    # Tamper-Evident Evidence Ledger & Ed25519 Checkpoint Signing (keys outside DB/Git)
    evidence_signing_key_id: str = "prison360-key-1"
    evidence_signing_private_key_pem: Optional[str] = None
    evidence_signing_key_path: Optional[str] = None
    evidence_require_checkpoint_verification: bool = False

    # Zero-Trust Security, MFA & Session Management
    mfa_enabled: bool = True
    mfa_required_for_admins: bool = False
    refresh_token_ttl_days: int = 7
    session_idle_timeout_minutes: int = 120
    login_max_attempts: int = 5
    login_lockout_minutes: int = 15
    reauthentication_window_minutes: int = 15
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    # Optional one-time administrator bootstrap (never hardcoded)
    bootstrap_admin_email: Optional[str] = None
    bootstrap_admin_password: Optional[str] = None
    bootstrap_admin_name: str = "System Administrator"

    # External team integration API key
    integration_api_key: str = Field(default="dev-integration-key-change-me")

    # Phase 28: Backup and Disaster Recovery Centre
    backup_storage_path: str = str(BACKEND_ROOT / "data" / "backups")
    backup_encryption_key: Optional[str] = None
    backup_rpo_minutes: int = 60
    backup_rto_minutes: int = 30
    backup_default_retention_days: int = 30
    backup_scheduler_enabled: bool = True

    # Phase 29: Advanced NLP & Sentiment Intelligence
    nlp_model_backend: str = "multilingual-lexical-contextual-v1"
    nlp_device: str = "cpu"
    nlp_confidence_floor: float = 0.45

    # Increment 5: At-Rest Audio & Transcript Encryption (env-supplied key only)
    data_encryption_key: Optional[str] = None

    # Optional Google Gemini Second-Stage Contextual Analyzer (off by default, synthetic/approved text only)
    gemini_enabled: bool = False
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.0-flash"
    gemini_timeout_seconds: int = 20
    gemini_max_retries: int = 2
    gemini_max_input_chars: int = 4000
    gemini_daily_limit: int = 200
    custom_keywords_path: str = str(BACKEND_ROOT / "app" / "config" / "custom_detection_keywords.yaml")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def storage_dir(self) -> Path:
        path = Path(self.local_storage_path)
        if not path.is_absolute():
            path = (BACKEND_ROOT / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_sqlite:
        db_path_str = settings.database_url.replace("sqlite:///", "", 1)
        db_path = Path(db_path_str)
        if db_path.parent:
            db_path.parent.mkdir(parents=True, exist_ok=True)
    _ = settings.storage_dir
    return settings
