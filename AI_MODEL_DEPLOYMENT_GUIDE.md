# PRISON360 — AI Model Deployment Guide (`AI_MODEL_DEPLOYMENT_GUIDE.md`)

- **Engine**: `faster-whisper` (`WHISPER_MODEL_SIZE=small`, or `WHISPER_ASR_MODEL=large-v3-turbo`).
- **Offline Cache**: Pre-download weights into `MODEL_DIR` or Hugging Face cache with `HF_HUB_DISABLE_XET=1`:
  ```powershell
  $env:HF_HUB_DISABLE_XET = "1"
  python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"
  ```
- **CPU Fallback**: Default `WHISPER_DEVICE=cpu`, `WHISPER_COMPUTE_TYPE=int8`. For NVIDIA GPUs, set `WHISPER_DEVICE=cuda` and `WHISPER_COMPUTE_TYPE=float16`.
- **Failure Handling**: Unavailable models return `TRANSCRIPTION_PENDING` without fabricating transcripts.
