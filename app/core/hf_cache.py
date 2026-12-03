"""Locate already-downloaded Hugging Face model snapshots so the app works offline."""

import os
from pathlib import Path
from typing import Optional

_WEIGHT_FILES = ("model.safetensors", "pytorch_model.bin")


def _hub_cache_dir() -> Path:
    """Hugging Face hub cache directory, honouring ``HF_HUB_CACHE`` and ``HF_HOME``."""
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"])
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]) / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def find_local_snapshot(repo_id: str, hub_dir: Optional[Path] = None) -> Optional[str]:
    """Return the newest *complete* cached snapshot of ``repo_id``, or None when there is none.

    A snapshot only counts as complete when it holds both ``config.json`` and a weights file:
    an interrupted download can leave extra snapshot folders with only some of the files.
    """
    snapshots_dir = (hub_dir or _hub_cache_dir()) / f"models--{repo_id.replace('/', '--')}" / "snapshots"
    if not snapshots_dir.is_dir():
        return None

    complete = [
        d
        for d in snapshots_dir.iterdir()
        if d.is_dir() and (d / "config.json").is_file() and any((d / w).is_file() for w in _WEIGHT_FILES)
    ]
    if not complete:
        return None
    return str(max(complete, key=lambda d: d.stat().st_mtime))
