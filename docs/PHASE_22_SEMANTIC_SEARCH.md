# PRISON360 – Phase 22: Semantic Intelligence Search

## 1. Search Architecture

Phase 22 adds multilingual semantic and hybrid transcript search while preserving existing keyword search (`GET /api/v1/transcripts/search`) and original transcript evidence:

- **Pluggable Embedding Engine (`backend/app/services/semantic_search.py`):**
  - `local-multilingual-dense-v1` (default, 256-d L2-normalized float32 vectors): pure-NumPy Unicode-preserving character n-gram + cross-lingual concept anchor projection supporting English, Kannada, Hindi, Tamil, Telugu, and Malayalam 100% offline on CPU.
  - `TransformersLocalEmbeddingProvider`: supports cached HuggingFace models (e.g. `intfloat/multilingual-e5-small`) via `transformers` with `local_files_only=True`. Never auto-downloads large models on startup and returns `503` if uncached.
- **Hybrid Ranking:**
  - Computes `similarity_score` (cosine similarity) and `keyword_score` (lexical overlap) independently.
  - Hybrid score: `0.65 * similarity_score + 0.35 * keyword_score`.
  - Relevance scores are investigative aids only and are never treated as threat probabilities.

---

## 2. Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `SEMANTIC_SEARCH_ENABLED` | `true` | Enable/disable semantic search & indexing |
| `EMBEDDING_MODEL` | `local-multilingual-dense-v1` | Local embedding model identifier |
| `EMBEDDING_DEVICE` | `cpu` | Inference device (`cpu` / `cuda`) |
| `EMBEDDING_BATCH_SIZE` | `16` | Batch size for embedding generation |
| `EMBEDDING_MAX_LENGTH` | `256` | Max token/character length |
| `EMBEDDING_STORAGE_BACKEND` | `sqlalchemy` | Vector storage backend (`sqlalchemy` / `pgvector`) |

---

## 3. Database & Migration Changes

- Migration: `backend/alembic/versions/20261230_phase22_semantic_search.py` (`revises = 20261230_phase21`).
- **`transcript_embeddings`:** Stores `segment_id`, `recording_id`, `live_session_id`, `prison_id`, SHA-256 `content_hash`, `model_name`, `model_version`, `dimensions`, `status` (`PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`, `OUTDATED`), `error_message`, and `embedding_vector` separately from `transcript_segments`.
- **`embedding_jobs`:** Tracks batch indexing and re-indexing progress (`total_segments`, `processed_segments`, `failed_segments`, `status`).

---

## 4. APIs

- `POST /api/v1/search/semantic`: Hybrid, semantic, or keyword search with `language_filter`, `date_from`, `date_to`, `recording_id`, `detection_category`, `similarity_threshold`, `limit`, and `offset`.
- `POST /api/v1/search/reindex`: Batch-indexes missing segments or re-indexes all segments when `reindex=true`.
- `GET /api/v1/search/status`: Reports model config, indexed vs. total segment counts, and latest job status.

---

## 5. Security & Privacy

- Enforces JWT authentication and `recordings:view` RBAC (`recordings:upload` for re-indexing).
- Enforces server-side prison-level isolation (blocks cross-prison `prison_id` overrides with `403`).
- Logs `SEMANTIC_SEARCH_EXECUTED` audit events with scope, mode, filters, and result count without storing raw free-text queries.
