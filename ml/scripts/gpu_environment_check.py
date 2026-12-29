"""Actual CUDA / GPU Execution Verification for PRISON360 (.venv-ml).

Does NOT rely on nvidia-smi alone. Allocates tensors, executes matrix
multiplication on CUDA, synchronizes, and measures VRAM usage.
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any, Dict


def run_gpu_check() -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "torch_installed": False,
        "torch_version": None,
        "torch_cuda_build": None,
        "cuda_available": False,
        "gpu_name": None,
        "total_vram_mb": None,
        "tensor_matmul_passed": False,
        "matmul_elapsed_ms": None,
        "allocated_vram_mb": None,
        "reserved_vram_mb": None,
        "peak_allocated_vram_mb": None,
        "error": None,
    }

    try:
        import torch
    except ImportError as exc:
        report["error"] = f"PyTorch is not installed in this environment: {exc}"
        return report

    report["torch_installed"] = True
    report["torch_version"] = torch.__version__
    report["torch_cuda_build"] = torch.version.cuda

    try:
        cuda_ok = bool(torch.cuda.is_available())
        report["cuda_available"] = cuda_ok
        if not cuda_ok:
            report["error"] = (
                "torch.cuda.is_available() returned False. "
                f"Installed build: {torch.__version__} (torch.version.cuda={torch.version.cuda}). "
                "Install an official Windows CUDA PyTorch wheel into ml/.venv-ml."
            )
            return report

        props = torch.cuda.get_device_properties(0)
        report["gpu_name"] = torch.cuda.get_device_name(0)
        report["total_vram_mb"] = round(props.total_memory / (1024 * 1024), 1)
        report["compute_capability"] = f"{props.major}.{props.minor}"

        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats(0)

        # Allocate two FP16/FP32 matrices and execute real matmul on CUDA
        size = 2048
        a = torch.randn((size, size), device="cuda", dtype=torch.float32)
        b = torch.randn((size, size), device="cuda", dtype=torch.float32)
        torch.cuda.synchronize()

        t0 = time.perf_counter()
        c = torch.matmul(a, b)
        torch.cuda.synchronize()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        # Verify result is finite and materialized
        checksum = float(c[0, 0].item())
        if checksum != checksum:  # NaN check
            raise RuntimeError("CUDA matmul produced NaN output.")

        report["tensor_matmul_passed"] = True
        report["matmul_size"] = f"{size}x{size} fp32"
        report["matmul_elapsed_ms"] = round(elapsed_ms, 2)
        report["matmul_sample_value"] = round(checksum, 4)
        report["allocated_vram_mb"] = round(torch.cuda.memory_allocated(0) / (1024 * 1024), 2)
        report["reserved_vram_mb"] = round(torch.cuda.memory_reserved(0) / (1024 * 1024), 2)
        report["peak_allocated_vram_mb"] = round(torch.cuda.max_memory_allocated(0) / (1024 * 1024), 2)

        del a, b, c
        torch.cuda.empty_cache()
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"

    return report


def main() -> int:
    result = run_gpu_check()
    print(json.dumps(result, indent=2))
    if result["tensor_matmul_passed"]:
        print("\nSTATUS: GPU_VERIFIED (actual CUDA tensor matmul executed and synchronized).")
        return 0
    print(f"\nSTATUS: GPU_NOT_READY — {result['error']}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

