"""Browser crawler interface (owned by workstream W2)."""

from __future__ import annotations

from pathlib import Path

from appmap.settings import Settings
from appmap.types import CrawlStats, DecideFn


def crawl(settings: Settings, run_dir: Path, seed: int, decide: DecideFn) -> CrawlStats:
    """Crawl the target web app through the browser UI and write JSONL crawl logs."""
    raise NotImplementedError("owned by W2")
