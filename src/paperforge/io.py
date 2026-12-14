from __future__ import annotations
import contextlib
import gzip
import hashlib
import json
import os
import traceback
from pathlib import Path
from datetime import datetime, timezone

class Blocked(RuntimeError):
    pass

def now():
    return datetime.now(timezone.utc).isoformat()

def read(path, expect=None):
    p = Path(path)
    try:
        if p.suffix == ".gz" or (not p.exists() and p.with_suffix(p.suffix + ".gz").exists()):
            gz_path = p if p.suffix == ".gz" else p.with_suffix(p.suffix + ".gz")
            with gzip.open(gz_path, "rt", encoding="utf-8") as f:
                raw = f.read()
        else:
            raw = p.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise Blocked(f"Encoding error reading {p}: {type(exc).__name__}: {exc}") from exc
    if raw.startswith("\ufeff"):
        raise Blocked(f"Malformed JSON in {p}: unexpected UTF-8 BOM")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise Blocked(f"Malformed JSON in {p}: {type(exc).__name__}: {exc}") from exc
    if expect is not None and not isinstance(data, expect):
        exp_name = expect.__name__ if isinstance(expect, type) else str(expect)
        raise Blocked(f"Invalid JSON shape in {p}: expected {exp_name}, got {type(data).__name__}")
    return data


def save_traceback(root, stage):
    tb_dir = Path(root) / "logs"
    tb_dir.mkdir(parents=True, exist_ok=True)
    safe_stage = str(stage).replace(":", "_").replace("/", "_")
    tb_path = tb_dir / f"error_{safe_stage}.log"
    tb_path.write_text(traceback.format_exc(), encoding="utf-8")
    return str(tb_path.relative_to(Path(root)))

def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)

def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def inside(root, relative):
    p = (Path(root) / relative).resolve()
    if not p.is_relative_to(Path(root).resolve()):
        raise Blocked(f"Path escapes run directory: {relative}")
    return p

def event(root, kind, **data):
    with (Path(root) / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"time": now(), "event": kind, **data}) + "\n")

@contextlib.contextmanager
def lock(root):
    path = Path(root) / "run.lock"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise Blocked("Another run may be active. Inspect run.lock; remove only after its process has stopped.")
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        path.unlink(missing_ok=True)
