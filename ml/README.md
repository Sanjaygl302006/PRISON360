# PRISON360 ML Platform

Modular, reproducible, privacy-first ML workspace for dataset management, audio preprocessing, training, evaluation, and model registry.

> **Important:** Operational evidence (`backend/data/evidence_vault`) is NEVER used automatically as training data. Only authorised, consented, or properly licensed research datasets may be imported.

## Setup Dedicated ML Environment (Does NOT touch backend env)

```powershell
cd D:\PRISON360\ml
python -m venv .venv-ml
.\.venv-ml\Scripts\Activate.ps1
# Install CUDA-enabled PyTorch matching your driver (RTX 3050 6GB):
# Visit https://pytorch.org/get-started/locally/
pip install -r requirements\training.txt
python scripts\environment_check.py
```

## External Storage Paths (Optional)

```powershell
$env:PRISON360_ML_DATA_ROOT = "D:\PRISON360_ML_DATA"
$env:PRISON360_ML_MODEL_ROOT = "D:\PRISON360_ML_MODELS"
```

## Run ML Platform Tests

```powershell
cd D:\PRISON360\ml
$env:PYTHONPATH = "src"
python -m pytest -v
```

