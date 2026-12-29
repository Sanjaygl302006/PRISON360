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

## Indian Audio & Speech Recognition Datasets

1. **IndicVoices – AI4Bharat** (`ai4bharat/IndicVoices`) — 22 Indian languages (including Kannada, Hindi, Tamil, Telugu, Assamese, Bengali, Bodo).
2. **Kathbath – AI4Bharat** (`ai4bharat/Kathbath`) — 12 Indian languages, 1,684 hours of labelled speech.
3. **Svarah – AI4Bharat** (`https://github.com/AI4Bharat/Svarah`) — Indian-accented English speech dataset.
4. **IndicVoices-R** (`https://github.com/AI4Bharat/IndicVoices-R`) — Multilingual Indian speech dataset.
5. **Lahaja – AI4Bharat** (`https://ai4bharat.iitm.ac.in/areas/asr/`) — Hindi speech dataset covering different Indian accents.

Example LoRA training with `train_indicvoices_asr.py`:

```powershell
$env:PYTHONPATH = "c:\Users\Sanjay G L\Music\PRISON360\ml\src"
.\ml\.venv-ml\Scripts\python.exe ml\scripts\train_indicvoices_asr.py --dataset ai4bharat/IndicVoices --languages assamese bengali bodo
.\ml\.venv-ml\Scripts\python.exe ml\scripts\train_indicvoices_asr.py --dataset ai4bharat/Kathbath --languages kannada hindi tamil
```

