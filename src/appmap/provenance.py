"""Run records: atomic writes, a run-directory lock, and reproducibility metadata.

Adapted from Juniper's evaluation harness (Group Project 2). The brief requires every
result to keep its seed, app snapshot, kit version and command line; ``run_metadata``
records those plus source hashes so a reported score can be traced to exact code.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import io
import json
import platform
import subprocess
import sys
from urllib.parse import quote, quote_plus
import zipfile
from pathlib import Path
from typing import BinaryIO

# Repository root. Assumes the editable install the README prescribes (pip install -e .).
ROOT = Path(__file__).resolve().parents[2]
SCHEMA_VERSION = 1
REDACTED = "<redacted>"

# Fields that must match for a run to be resumed instead of restarted.
COMPATIBILITY = (
    "schema_version", "app_url", "username", "seed", "app_snapshot", "kit_version",
    "browser_version", "source_sha256",
)


def atomic_json(path: Path, value: object) -> None:
    """Write JSON so a crash never leaves a half-written file behind."""
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


@contextmanager
def run_lock(run_dir: Path) -> Iterator[None]:
    """Stop two crawls writing one run directory. The OS releases it on crash.

    A second lock on a held directory raises OSError immediately.
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    with (run_dir / ".run.lock").open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        _lock(handle, unlock=False)
        try:
            yield
        finally:
            handle.seek(0)
            _lock(handle, unlock=True)


def _lock(handle: BinaryIO, *, unlock: bool) -> None:
    if sys.platform == "win32":
        import msvcrt
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK if unlock else msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN if unlock else fcntl.LOCK_EX | fcntl.LOCK_NB)


def source_hashes(root: Path = ROOT) -> dict[str, str]:
    source = root / "src"
    if not source.is_dir():
        raise RuntimeError(f"{source} not found: install with `pip install -e .` from the repo")
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(source.rglob("*.py"))
    }


def _git(*args: str) -> str | None:
    try:
        result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def redact_argv(argv: Sequence[str], secrets: Sequence[str]) -> list[str]:
    """Replace any argument containing a secret value, in case one was typed on the CLI."""
    live = [s for s in secrets if s]
    return [REDACTED if any(s in arg for s in live) else arg for arg in argv]


def run_metadata(*, app_url: str, username: str, seed: int, app_snapshot: str, kit_version: str,
                 browser_version: str, secrets: Sequence[str],
                 argv: Sequence[str] | None = None) -> dict[str, object]:
    """Everything needed to reproduce a run.

    ``secrets`` (e.g. the password) are scrubbed from the recorded command line.
    ``app_snapshot`` and ``kit_version`` are required by the brief for every result.
    """
    for name, value in (("app_snapshot", app_snapshot), ("kit_version", kit_version),
                        ("browser_version", browser_version)):
        if not value:
            raise ValueError(f"{name} is required for a reportable run")
    status = _git("status", "--porcelain")
    return {
        "schema_version": SCHEMA_VERSION,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "command_line": redact_argv(sys.argv if argv is None else argv, secrets),
        "app_url": app_url,
        "username": username,
        "seed": seed,
        "app_snapshot": app_snapshot,
        "kit_version": kit_version,
        "browser_version": browser_version,
        "git_commit": _git("rev-parse", "HEAD"),
        "working_tree_dirty": bool(status) if status is not None else None,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "source_sha256": source_hashes(),
    }


def write_run_header(run_dir: Path, metadata: dict[str, object]) -> None:
    """Record metadata.json and the installed dependencies at run start.

    ``--exclude-editable`` keeps this machine's local checkout path out of the record.
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    atomic_json(run_dir / "metadata.json", metadata)
    pip = [sys.executable, "-m", "pip"]
    version = subprocess.run([*pip, "--version"], capture_output=True, text=True, check=False).stdout
    freeze = subprocess.run([*pip, "freeze", "--exclude-editable"],
                            capture_output=True, text=True, check=False).stdout
    pip_name = version.split(" from ")[0].strip()
    (run_dir / "dependencies.txt").write_text(f"# {pip_name}\n{freeze}", encoding="utf-8")


def find_secret(run_dir: Path, secret: str) -> list[Path]:
    """Files under run_dir that contain the secret. Must be empty before committing a run.

    Checks raw, URL-encoded (HAR form posts) and JSON-escaped forms, and looks inside
    zip files (Playwright traces) at any depth, whatever they are named. A zip that
    can't be opened is reported as a hit: an unreadable file can't be cleared.
    """
    if not secret:
        return []
    forms = (secret, quote(secret, safe=""), quote_plus(secret),
             json.dumps(secret)[1:-1], json.dumps(secret, ensure_ascii=False)[1:-1])
    needles = {f.encode("utf-8") for f in forms}

    def leaks(data: bytes, depth: int = 0) -> bool:
        if any(n in data for n in needles):
            return True
        if depth >= 5 or not data.startswith(b"PK"):
            return False
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                return any(leaks(archive.read(name), depth + 1) for name in archive.namelist())
        except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
            return True

    return [p for p in sorted(run_dir.rglob("*")) if p.is_file() and leaks(p.read_bytes())]


def validate_resume(saved: dict[str, object], current: dict[str, object]) -> None:
    changed = [f for f in COMPATIBILITY
               if f not in saved or f not in current or saved[f] != current[f]]
    if changed:
        raise ValueError("Resume settings or code changed: " + ", ".join(changed)
                         + ". Use a new run directory.")
