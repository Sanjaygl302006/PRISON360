"""Environment, CUDA tensor execution, RAM, disk, and ML dependency checker."""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict


def check_environment(run_gpu_benchmark: bool = True) -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "python_version": sys.version.split()[0],
        "python_executable": sys.executable,
        "virtual_env": os.environ.get("VIRTUAL_ENV"),
        "packages": {},
        "missing_packages": [],
        "cuda": {
            "available": False,
            "build_version": None,
            "device_name": None,
            "total_vram_mb": None,
            "tensor_op_ok": False,
            "benchmark_ms": None,
            "error": None,
        },
        "disk": {},
    }

    for drive in ("C:\\", "D:\\"):
        p = Path(drive)
        if p.exists():
            try:
                usage = shutil.disk_usage(drive)
                report["disk"][drive] = {
                    "total_gb": round(usage.total / (1024**3), 2),
                    "free_gb": round(usage.free / (1024**3), 2),
                }
            except Exception as exc:
                report["disk"][drive] = {"error": str(exc)}

    for pkg in ("torch", "torchaudio", "transformers", "datasets", "soundfile", "librosa", "sklearn", "pandas", "numpy", "yaml", "tqdm", "matplotlib", "faster_whisper", "pyannote.audio"):
        top = pkg.split(".")[0]
        try:
            mod = __import__(pkg) if "." in pkg else __import__(top)
            report["packages"][pkg] = getattr(mod, "__version__", "importable")
        except Exception:
            report["missing_packages"].append(pkg)

    try:
        import torch

        report["cuda"]["build_version"] = torch.version.cuda
        avail = bool(torch.cuda.is_available())
        report["cuda"]["available"] = avail
        if avail:
            props = torch.cuda.get_device_properties(0)
            report["cuda"]["device_name"] = props.name
            report["cuda"]["total_vram_mb"] = round(props.total_memory / (1024**2), 1)
            if run_gpu_benchmark:
                a = torch.randn(1024, 1024, device="cuda")
                b = torch.randn(1024, 1024, device="cuda")
                torch.cuda.synchronize()
                t0 = time.perf_counter()
                _ = a @ b
                torch.cuda.synchronize()
                report["cuda"]["benchmark_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                report["cuda"]["tensor_op_ok"] = True
        else:
            report["cuda"]["error"] = "PyTorch reports torch.cuda.is_available() == False (likely CPU-only wheel installed)."
    except Exception as exc:
        report["cuda"]["error"] = f"{type(exc).__name__}: {exc}"

    return report


if __name__ == "__main__":
    print(json.dumps(check_environment(), indent=2))

