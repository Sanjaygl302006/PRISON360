# PRISON360 – Phase 22 Implementation Audit (Semantic Intelligence Search)

## 1. Existing Functionality & Reusable Components

- **Transcript Storage & Search (`backend/app/models/entities.py`, `backend/app/api/router.py`):**
  - `TranscriptSegment` stores `recording_id`, `live_session_id`, `segment_index`, `start_time_sec`, `end_time_sec`, `speaker_label`, `language_code`, `language_label`, `source_language_code`, `text_mode`, `text`, `translated_text`, `asr_confidence`, `is_flagged`.
  - `TranscriptCorrection` stores manual officer edits separately from `TranscriptSegment.text` so original AI transcripts are never overwritten.
  - `GET /api/v1/transcripts/search` provides keyword (`ILIKE`), language, category, recording, incident, status, and date filtering with prison-level isolation and `recordings:view` RBAC.
- **Language Identification (`backend/app/services/language_id.py`):**
  - `identify_segment_language` detects `en`, `kn`, `hi`, `ta`, `te`, `ml`, `kn-en`, `und` using Unicode script ranges and lexical cues.
- **Auth, RBAC & Isolation (`backend/app/core/security.py`, `backend/app/api/router.py`):**
  - JWT auth + `require_permissions(...)` + `_assert_linked_prison_scope` + `record_audit_event`.
- **Frontend Search UI (`frontend/src/app/intelligence/page.tsx`, `frontend/src/app/transcripts/page.tsx`):**
  - `/transcripts` provides keyword search, language/category/date/flagged filters, and segment correction/translation.
  - `/intelligence` displays ASR/classifier status and interactive text evaluation.

---

## 2. Environment & Dependency Assessment

- Installed Python packages verified in `backend`: `numpy 2.4.6`, `scikit-learn 1.10.0`, `transformers 5.27.1`, `torch 2.13.0+cpu`, `faster_whisper 1.2.1`.
- `sentence_transformers` and `pgvector` are **not** installed in the current environment.
- Therefore:
  - **Model Strategy:** Support a pluggable embedding engine:
    1. `intfloat/multilingual-e5-small` (384-d) via `transformers` (`local_files_only=True` — never auto-downloads at startup; raises clear `EmbeddingModelUnavailableError` if weights are not cached locally).
    2. `local-multilingual-dense-v1` (256-d) using pure-NumPy Unicode-preserving character n-gram + cross-lingual semantic anchor projection, runnable 100% offline on CPU with zero external downloads.
  - **Vector Storage Strategy:** Dedicated `transcript_embeddings` table in SQLAlchemy 2 (JSON float vector + metadata, compatible with both SQLite development and PostgreSQL production, with `EMBEDDING_STORAGE_BACKEND` config key for future `pgvector` extension without changing the production DB engine).

---

## 3. Proposed Changes & Migration Requirements

1. **Configuration (`backend/app/core/config.py`, `.env.example`):**
   - Add `SEMANTIC_SEARCH_ENABLED`, `EMBEDDING_MODEL`, `EMBEDDING_DEVICE`, `EMBEDDING_BATCH_SIZE`, `EMBEDDING_MAX_LENGTH`, `EMBEDDING_STORAGE_BACKEND`.
2. **Database & Alembic Migration (`backend/app/models/entities.py`, `backend/alembic/versions/20261230_phase22_semantic_search.py`):**
   - `transcript_embeddings` table (`id`, `segment_id`, `recording_id`, `live_session_id`, `prison_id`, `content_hash`, `model_name`, `model_version`, `dimensions`, `status`, `error_message`, `embedding_vector`, `created_at`, `updated_at`) with unique/lookup indexes.
   - `embedding_jobs` table (`id`, `job_type`, `model_name`, `status`, `total_segments`, `processed_segments`, `failed_segments`, `error_message`, `requested_by_id`, `created_at`, `completed_at`).
3. **Embedding & Hybrid Search Service (`backend/app/services/semantic_search.py`):**
   - Unicode-safe normalization (NFKC + whitespace collapse, preserving Kannada/Hindi/Tamil/Telugu/Malayalam scripts).
   - SHA-256 `content_hash` deduplication (`PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`, `OUTDATED`).
   - Batched embedding generation, retry/re-index support, and hybrid ranking combining keyword match score + cosine similarity score separately (never presenting similarity as threat probability).
4. **APIs (`backend/app/api/router.py`, `backend/app/schemas/api.py`):**
   - `POST /api/v1/search/semantic` (JWT + `recordings:view` RBAC + prison-level isolation + privacy-safe audit logging without storing raw free-text queries).
   - `POST /api/v1/search/reindex` and `GET /api/v1/search/status` (administrative re-indexing & job progress).
5. **Frontend (`frontend/src/app/intelligence/page.tsx`):**
   - Upgrade `/intelligence` with a full Semantic & Hybrid Intelligence Search workspace (mode selector: `hybrid` / `semantic` / `keyword`, language/date/recording/category filters, separate keyword & semantic relevance bars, original language badges, and direct links to `/recordings` and `/transcripts`).
