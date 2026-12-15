"""
Checkpoint manager for resumable Global LightGBM training.

Provides atomic, validated checkpoint save/load for chunk-level progress.
"""
import json
import hashlib
import os
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

CHECKPOINT_DIR = Path(__file__).resolve().parent.parent / "checkpoints"
CHECKPOINT_FILE = "phase2_global_lgbm_checkpoint.json"
MODEL_FILE = "phase2_global_lgbm_booster.txt"


def _atomic_write(path: Path, content: str):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def config_hash(chunk_days, max_rows_per_chunk, num_boost_round, early_stopping_rounds, train_start, train_end, val_frac):
    payload = f"{chunk_days}|{max_rows_per_chunk}|{num_boost_round}|{early_stopping_rounds}|{train_start}|{train_end}|{val_frac}"
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def save_checkpoint(meta: Dict[str, Any], model_path: Optional[Path] = None):
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    # Save model first (atomic replace)
    if model_path is not None and model_path.exists():
        target = CHECKPOINT_DIR / MODEL_FILE
        # copy via temp
        tmp = target.with_suffix(".tmp")
        shutil.copyfile(model_path, tmp)
        os.replace(tmp, target)
    meta_path = CHECKPOINT_DIR / CHECKPOINT_FILE
    _atomic_write(meta_path, json.dumps(meta, indent=2, default=str))
    return meta_path


def load_checkpoint() -> Optional[Dict[str, Any]]:
    meta_path = CHECKPOINT_DIR / CHECKPOINT_FILE
    if not meta_path.exists():
        return None
    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def checkpoint_model_path() -> Path:
    return CHECKPOINT_DIR / MODEL_FILE


def validate_checkpoint(ckpt: Dict[str, Any], expected: Dict[str, Any]) -> (bool, str):
    if ckpt is None:
        return False, "No checkpoint found."
    for key in ("window_label", "config_hash", "chunk_days", "max_rows_per_chunk"):
        if key in expected and ckpt.get(key) != expected[key]:
            return False, f"Checkpoint mismatch on {key}: {ckpt.get(key)} != {expected[key]}"
    if ckpt.get("status") != "chunk_complete":
        return False, f"Checkpoint status not chunk_complete: {ckpt.get('status')}"
    mp = checkpoint_model_path()
    if not mp.exists():
        return False, "Checkpoint model file missing."
    return True, "OK"


def clear_checkpoint():
    for p in (CHECKPOINT_DIR / CHECKPOINT_FILE, CHECKPOINT_DIR / MODEL_FILE):
        if p.exists():
            p.unlink()