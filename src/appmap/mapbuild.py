"""Application map builder interface (owned by workstream W4)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build(run_dir: Path, app_url: str) -> dict[str, Any]:
    """Build the map submission payload (excluding ``meta``) from crawl logs in ``run_dir``."""
    raise NotImplementedError("owned by W4")
