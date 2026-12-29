"""Small synthetic GPU text-classification benchmark for RTX 3050 verification.

IMPORTANT:
- This is a HARDWARE/ENVIRONMENT BENCHMARK ONLY.
- It uses randomly generated token IDs and synthetic binary labels.
- It does NOT represent PRISON360 model accuracy or threat-detection performance.
- It does NOT touch any existing checkpoints or the model registry.
"""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path


def main() -> int:
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    if not torch.cuda.is_available():
        print("STATUS: GPU_NOT_READY (torch.cuda.is_available() == False)")
        return 1

    device = torch.device("cuda")
    torch.manual_seed(42)
    torch.cuda.manual_seed_all(42)
    torch.cuda.init()
    _ = torch.cuda.get_device_properties(0)
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats(0)

    vocab_size = 5000
    seq_len = 96
    embed_dim = 256
    num_samples = 512
    batch_size = 32
    epochs = 4

    # Synthetic separable dataset so loss drops cleanly during sanity check
    x = torch.randint(1, vocab_size, (num_samples, seq_len))
    # Inject a deterministic signal token (token 77 -> class 1, token 88 -> class 0)
    y = torch.randint(0, 2, (num_samples,))
    for i in range(num_samples):
        x[i, 0] = 77 if y[i].item() == 1 else 88

    loader = DataLoader(TensorDataset(x, y), batch_size=batch_size, shuffle=True)

    class CompactTextClassifier(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.emb = nn.Embedding(vocab_size, embed_dim)
            enc_layer = nn.TransformerEncoderLayer(
                d_model=embed_dim, nhead=4, dim_feedforward=512, dropout=0.1, batch_first=True
            )
            self.encoder = nn.TransformerEncoder(enc_layer, num_layers=2)
            self.head = nn.Linear(embed_dim, 2)

        def forward(self, ids: torch.Tensor) -> torch.Tensor:
            h = self.emb(ids)
            h = self.encoder(h).mean(dim=1)
            return self.head(h)

    model = CompactTextClassifier().to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3)
    loss_fn = nn.CrossEntropyLoss()
    scaler = torch.amp.GradScaler("cuda")

    epoch_losses = []
    t0 = time.perf_counter()
    for ep in range(1, epochs + 1):
        model.train()
        total_loss = 0.0
        for bx, by in loader:
            bx = bx.to(device, non_blocking=True)
            by = by.to(device, non_blocking=True)
            opt.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", dtype=torch.float16):
                logits = model(bx)
                loss = loss_fn(logits, by)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            total_loss += float(loss.item()) * bx.size(0)
        epoch_losses.append(round(total_loss / num_samples, 5))

    torch.cuda.synchronize()
    train_sec = round(time.perf_counter() - t0, 3)
    peak_alloc_mb = round(torch.cuda.max_memory_allocated(0) / (1024 * 1024), 2)
    peak_res_mb = round(torch.cuda.max_memory_reserved(0) / (1024 * 1024), 2)

    # Checkpoint save & reload verification in isolated temp directory
    with tempfile.TemporaryDirectory(prefix="p360_gpu_bench_") as tmpdir:
        ckpt_path = Path(tmpdir) / "bench_model.pt"
        torch.save(model.state_dict(), ckpt_path)
        size_mb = round(ckpt_path.stat().st_size / (1024 * 1024), 2)

        reloaded = CompactTextClassifier().to(device)
        reloaded.load_state_dict(torch.load(ckpt_path, map_location=device, weights_only=True))
        reloaded.eval()

        sample_in = x[:4].to(device)
        model.eval()
        with torch.no_grad():
            diff = float((model(sample_in) - reloaded(sample_in)).abs().max().item())

    result = {
        "benchmark_type": "SYNTHETIC_ENVIRONMENT_BENCHMARK_NOT_PRISON360_ACCURACY",
        "device": torch.cuda.get_device_name(0),
        "torch_version": torch.__version__,
        "cuda_build": torch.version.cuda,
        "precision": "fp16_amp",
        "num_samples": num_samples,
        "batch_size": batch_size,
        "epochs": epochs,
        "epoch_losses": epoch_losses,
        "loss_decreased": epoch_losses[-1] < epoch_losses[0],
        "training_time_sec": train_sec,
        "peak_allocated_vram_mb": peak_alloc_mb,
        "peak_reserved_vram_mb": peak_res_mb,
        "checkpoint_size_mb": size_mb,
        "reload_max_logit_diff": round(diff, 7),
        "checkpoint_reload_ok": diff < 1e-5,
    }
    print(json.dumps(result, indent=2))
    ok = result["loss_decreased"] and result["checkpoint_reload_ok"]
    print("\nSTATUS:", "GPU_BENCHMARK_PASSED" if ok else "GPU_BENCHMARK_FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

