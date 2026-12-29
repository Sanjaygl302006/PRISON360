"""Take a small sample from 5 AI4Bharat datasets and combine them into one CSV.

Saves audio clips and all_datasets.csv under PRISON360_ML_DATA_ROOT/processed/combined_ai4bharat.
"""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path

from datasets import Audio, get_dataset_config_names, load_dataset

from prison360_ml.utils.paths import ensure_workspace_dirs

LANGUAGES = {"kannada": ["kannada", "kn"], "hindi": ["hindi", "hi"]}
DATASETS = [
    "ai4bharat/IndicVoices",
    "ai4bharat/Kathbath",
    "ai4bharat/indicvoices_r",
    "ai4bharat/Svarah",   # English only
    "ai4bharat/Lahaja",   # Hindi only
]


def pick_configs(name: str, hf_token: str | None = None):
    """Return (language, config) pairs to download."""
    if name.endswith("Svarah"):
        return [("english", None)]
    if name.endswith("Lahaja"):
        return [("hindi", None)]
    configs = get_dataset_config_names(name, token=hf_token)
    return [
        (lang, c)
        for lang, names in LANGUAGES.items()
        for c in configs
        if c.lower() in names
    ]


def first_value(row: dict, keys: tuple[str, ...]) -> str:
    return str(next((row[k] for k in keys if row.get(k)), "")).strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Sample and combine 5 AI4Bharat ASR datasets.")
    parser.add_argument("--samples", type=int, default=50, help="Clips per dataset and language.")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output directory (defaults to processed/combined_ai4bharat).")
    args = parser.parse_args()

    dirs = ensure_workspace_dirs()
    out_dir = (args.out_dir or (dirs["processed"] / "combined_ai4bharat")).resolve()
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "all_datasets.csv"
    hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["dataset", "language", "audio_file", "text"])
        for name in DATASETS:
            short = name.split("/")[1]
            try:
                for lang, config in pick_configs(name, hf_token=hf_token):
                    splits = load_dataset(name, config, streaming=True, token=hf_token)
                    split = next(
                        (s for s in ("valid", "validation", "test") if s in splits),
                        list(splits)[0],
                    )
                    data = splits[split]
                    columns = data.features or next(iter(data)).keys()
                    audio_col = next(c for c in ("audio_filepath", "audio") if c in columns)
                    data = data.cast_column(audio_col, Audio(decode=False))
                    for i, row in enumerate(data.take(args.samples)):
                        audio = row[audio_col]
                        ext = Path(audio.get("path") or "").suffix or ".wav"
                        clip_path = audio_dir / f"{short}_{lang}_{i}{ext}"
                        if audio.get("bytes"):
                            clip_path.write_bytes(audio["bytes"])
                        text = first_value(row, ("text", "normalized", "transcript", "verbatim"))
                        writer.writerow([short, lang, str(clip_path), text])
                    print(f"OK: {short} ({lang})")
            except Exception as error:
                print(f"SKIPPED {short}: {error}")

    print(f"Done. See {csv_path} and {audio_dir}")


if __name__ == "__main__":
    main()
