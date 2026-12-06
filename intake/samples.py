"""Helpers for loading the synthetic sample bundles in data/samples/."""
from pathlib import Path

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "data" / "samples"


def list_samples() -> list:
    return sorted(p.name for p in SAMPLES_DIR.iterdir() if p.is_dir())


def load_sample(name: str) -> list:
    folder = SAMPLES_DIR / name
    return [{"file_name": p.name, "text": p.read_text(encoding="utf-8")}
            for p in sorted(folder.iterdir()) if p.suffix.lower() in {".txt", ".md"}
            and p.name.lower() != "readme.md"]
