from __future__ import annotations
import contextlib
import gzip
import hashlib
import json
import os
import socket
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
    rel_str = str(relative)
    if rel_str.startswith("\\\\") or (len(rel_str) >= 2 and rel_str[1] == ":" and rel_str[0].isalpha()):
        raise Blocked(f"Path escapes run directory: {relative}")
    p = (Path(root) / relative).resolve()
    if not p.is_relative_to(Path(root).resolve()):
        raise Blocked(f"Path escapes run directory: {relative}")
    return p

def event(root, kind, **data):
    with (Path(root) / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"time": now(), "event": kind, **data}) + "\n")

def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


@contextlib.contextmanager
def lock(root, force_unlock=False):
    path = Path(root) / "run.lock"
    if force_unlock and path.exists():
        path.unlink(missing_ok=True)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError:
            try:
                info = json.loads(path.read_text(encoding="utf-8"))
                if (
                    isinstance(info, dict)
                    and info.get("hostname") == socket.gethostname()
                    and isinstance(info.get("pid"), int)
                    and not _pid_alive(info["pid"])
                ):
                    path.unlink(missing_ok=True)
                    continue
            except Exception:
                pass
            raise Blocked("Another run may be active. Inspect run.lock; use --force-unlock only after confirming its process has stopped.")
    try:
        payload = json.dumps({"pid": os.getpid(), "hostname": socket.gethostname(), "started_at": now()})
        os.write(fd, payload.encode("utf-8"))
        os.close(fd)
        yield
    finally:
        path.unlink(missing_ok=True)
