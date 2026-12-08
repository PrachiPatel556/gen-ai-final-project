"""Safety policy interface (owned by workstream W3)."""

from __future__ import annotations

from appmap.types import Decision, Element, PageContext


def decide(element: Element, page: PageContext) -> Decision:
    """Return the safety policy decision for interacting with ``element`` on ``page``."""
    raise NotImplementedError("owned by W3")
