"""Guard the brief's rules in code: no control plane, DB, answer key or hint attributes."""

from __future__ import annotations

from pathlib import Path
import re

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
FORBIDDEN = (r"\b5051\b", r"data-page", r"data-mid", r"answer_key", r"sqlite", r"\.db\b")


@pytest.mark.parametrize("token", FORBIDDEN)
def test_src_never_references_forbidden_sources(token: str) -> None:
    hits = [p.relative_to(SRC).as_posix() for p in SRC.rglob("*.py")
            if re.search(token, p.read_text(encoding="utf-8"))]
    assert not hits, f"{token!r} found in {hits}"


def test_patterns_match_what_they_should() -> None:
    assert re.search(FORBIDDEN[0], "http://127.0.0.1:5051/")
    assert not re.search(FORBIDDEN[0], "150512")
    assert re.search(FORBIDDEN[-1], "open('app.db')")
    assert not re.search(FORBIDDEN[-1], "import foo.dbutils")
