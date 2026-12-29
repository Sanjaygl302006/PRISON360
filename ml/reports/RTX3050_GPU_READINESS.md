# PRISON360 — RTX 3050 GPU Enablement & ML Environment Readiness Report

**Date:** 2026-12-29  
**Target Environment:** `D:\PRISON360\ml\.venv-ml` (Python `3.10.6`)  
**Global Python Status:** Untouched (`torch 2.2.2+cpu`, `cuda=None`)  

---

## 1. Verdict

**GPU_VERIFIED & TRAINING_READY (Environment Only)**

Actual CUDA tensor allocation, matrix multiplication, synchronization, and FP16 AMP Transformer training + checkpoint save/reload executed cleanly on the **NVIDIA GeForce RTX 3050 6GB Laptop GPU** inside the isolated `ml/.venv-ml` virtual environment.

---

## 2. Verified Hardware & Driver Information

| Property | Verified Value |
|---|---|
| **GPU Name** | `NVIDIA GeForce RTX 3050 6GB Laptop GPU` (WDDM) |
| **Compute Capability** | `8.6` (Ampere) |
| **Total VRAM** | **`6143.5 MB`** (`6144 MiB`, ~`181 MiB` baseline OS usage) |
| **NVIDIA Driver Version** | **`617.71`** |
| **Driver CUDA UMD Version** | `13.4` *(driver ceiling; not standalone toolkit version)* |
| **Standalone `nvcc` / CUDA Toolkit** | Not installed (not required — PyTorch CUDA wheel bundles runtime libs) |
| **PyTorch Version (`.venv-ml`)** | **`2.6.0+cu124`** |
| **PyTorch CUDA Runtime Build** | **`12.4`** |
| **`torch.cuda.is_available()`** | **`True`** |
| **Global Python `torch` (Backend)** | **`2.2.2+cpu`** (`cuda=None`, untouched) |

---

## 3. CUDA Tensor Verification Output (`ml/scripts/gpu_environment_check.py`)

```json
{
  "python_executable": "D:\\PRISON360\\ml\\.venv-ml\\Scripts\\python.exe",
  "python_version": "3.10.6",
  "torch_installed": true,
  "torch_version": "2.6.0+cu124",
  "torch_cuda_build": "12.4",
  "cuda_available": true,
  "gpu_name": "NVIDIA GeForce RTX 3050 6GB Laptop GPU",
  "total_vram_mb": 6143.5,
  "tensor_matmul_passed": true,
  "matmul_elapsed_ms": 163.76,
  "allocated_vram_mb": 56.12,
  "reserved_vram_mb": 68.0,
  "peak_allocated_vram_mb": 56.12,
  "error": null,
  "compute_capability": "8.6",
  "matmul_size": "2048x2048 fp32",
  "matmul_sample_value": -8.4917
}
```
**Status:** `STATUS: GPU_VERIFIED (actual CUDA tensor matmul executed and synchronized).`

---

## 4. Synthetic GPU Training Benchmark (`ml/scripts/gpu_training_benchmark.py`)

> **Disclaimer:** *This is a **SYNTHETIC ENVIRONMENT BENCHMARK ONLY** (random token IDs with deterministic signal token). It does **NOT** represent PRISON360 threat-detection accuracy or production model performance.*

```json
{
  "benchmark_type": "SYNTHETIC_ENVIRONMENT_BENCHMARK_NOT_PRISON360_ACCURACY",
  "device": "NVIDIA GeForce RTX 3050 6GB Laptop GPU",
  "torch_version": "2.6.0+cu124",
  "cuda_build": "12.4",
  "precision": "fp16_amp",
  "num_samples": 512,
  "batch_size": 32,
  "epochs": 4,
  "epoch_losses": [0.75693, 0.07162, 0.00841, 0.00829],
  "loss_decreased": true,
  "training_time_sec": 1.315,
  "peak_allocated_vram_mb": 110.79,
  "peak_reserved_vram_mb": 122.0,
  "checkpoint_size_mb": 8.92,
  "reload_max_logit_diff": 0.0,
  "checkpoint_reload_ok": true
}
```
**Status:** `STATUS: GPU_BENCHMARK_PASSED`

---

## 5. Installed Training Stack (`ml/.venv-ml`)

| Package | Version |
|---|---|
| `torch` | `2.6.0+cu124` (installed from local resumable wheel `D:\PRISON360\ml\.wheel_cache\torch-2.6.0+cu124-cp310-cp310-win_amd64.whl`, `2,532,341,467 bytes`, downloaded in `4m50s`) |
| `transformers` | `4.57.6` |
| `peft` | `0.21.3` |
| `accelerate` | `1.15.0` |
| `tokenizers` | `0.22.2` |
| `evaluate` | `0.4.6` |
| `safetensors` | `0.8.0` |
| `datasets` | `5.0.1` |
| `huggingface-hub` | `0.36.2` |
| `pyarrow` | `25.0.1` |
| `psutil` | `7.2.2` |
| `numpy` / `pandas` / `scikit-learn` / `scipy` / `av` / `matplotlib` / `pytest` | `2.2.6` / `2.3.3` / `1.7.2` / `1.15.3` / `17.1.0` / `3.10.9` / `9.2.0` |

**Regression check:** `D:\PRISON360\ml\.venv-ml\Scripts\python.exe -m pytest -v` → **`5 passed in 4.21s`**.

---

## 6. Disk Space (After Installation)

| Drive | Total | Free Before | Free After | Delta |
|---|---:|---:|---:|---:|
| **`C:\`** | `268.4 GB` | `59.8 GB` | **`59.8 GB`** | `0.0 GB` *(used `--no-cache-dir`)* |
| **`D:\`** | `241.1 GB` | `71.7 GB` | **`64.1 GB`** | `-7.6 GB` *(venv CUDA libs + `2.4 GB` cached wheel)* |

*Cleanup note:* `D:\PRISON360\ml\.wheel_cache\torch-2.6.0+cu124-cp310-cp310-win_amd64.whl` (`2.4 GB`) can be deleted later if you want to reclaim space on `D:` (keep out of git).

---

## 7. Remaining Compatibility Notes
- **Global Python (backend)** intentionally remains on `torch 2.2.2+cpu` so existing FastAPI + `faster-whisper (small, int8)` backend behavior is unaffected.
- **`torchaudio` / `torchvision`** were intentionally skipped to save bandwidth and disk space (not needed for text classification / MuRIL LoRA).
- **Production classifier training** has **not** been started — awaiting clean deduplicated/prison-domain dataset before launching `train_muril_lora.py`.
- **`train_muril_lora.py` API compatibility:** Verify `TrainingArguments(..., tokenizer=...)` warning in `transformers 4.57.6` (prefers `processing_class=tokenizer`) when running the first real LoRA job.
- **No model registry entries or existing checkpoints were modified.**

---

## 8. Verification Commands
```powershell
# Actual CUDA tensor & VRAM verification
D:\PRISON360\ml\.venv-ml\Scripts\python.exe D:\PRISON360\ml\scripts\gpu_environment_check.py

# Synthetic FP16 AMP training benchmark & checkpoint reload sanity check
D:\PRISON360\ml\.venv-ml\Scripts\python.exe D:\PRISON360\ml\scripts\gpu_training_benchmark.py

# ML platform regression tests
cd D:\PRISON360\ml
.\.venv-ml\Scripts\python.exe -m pytest -v
```

