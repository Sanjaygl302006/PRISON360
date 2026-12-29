# PRISON360 — ML Architecture

- **Separation of Concerns:** `ml/` is isolated from `backend/` and `frontend/`. Training never runs inside web request handlers.
- **External Configurable Storage:** Controlled by `PRISON360_ML_DATA_ROOT`, `PRISON360_ML_MODEL_ROOT`, `PRISON360_ML_EXPERIMENTS_ROOT`, and `PRISON360_ML_REPORTS_ROOT`.
- **Leakage-Free Splitting:** `datasets/splitting.py` groups records by `anonymous_speaker_id` or `conversation_id` and refuses to silently overwrite existing split manifests.
- **Hardware Target (RTX 3050 6 GB VRAM):** Prioritize TF-IDF + Logistic Regression baselines and compact LoRA/PEFT fine-tuning (`fp16`, small batch size, gradient accumulation) rather than training foundation models from scratch.
- **Model Governance:** `checkpoints/registry.py` enforces explicit `APPROVED` status before `DEPLOYED`.
- **Research Safety:** AI outputs remain review suggestions requiring human verification. Anonymous acoustic speaker IDs are never mapped to real-world identities.

