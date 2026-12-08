"""Shared contract types and workstream interface aliases for appmap."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypeAlias

from appmap.settings import Settings

ActionKind: TypeAlias = Literal[
    "click",
    "submit",
    "submit_empty",
    "dry_click",
    "select_each",
    "skip",
]


@dataclass(frozen=True)
class Element:
    """Normalized interactive DOM control captured by the crawler (W2) for policy (W3)."""

    role: str
    name: str
    tag: str
    selector: str
    href: str | None = None
    form_id: str | None = None
    form_method: str | None = None
    form_action: str | None = None
    input_name: str | None = None
    required: bool = False
    has_confirm: bool | None = None
    options: tuple[str, ...] = ()


@dataclass(frozen=True)
class PageContext:
    """Minimal page state passed to the safety policy for an action decision."""

    url: str
    final_url: str
    status: int
    title: str


@dataclass(frozen=True)
class Decision:
    """Safety policy outcome controlling how the crawler handles a control."""

    action: ActionKind
    reason: str


@dataclass(frozen=True)
class CrawlStats:
    """Summary counts returned by the crawler for submission metadata."""

    actions: int
    pages: int
    blocked: int
    llm_calls: int


DecideFn: TypeAlias = Callable[[Element, PageContext], Decision]
CrawlFn: TypeAlias = Callable[[Settings, Path, int, DecideFn], CrawlStats]
BuildFn: TypeAlias = Callable[[Path, str], dict[str, Any]]
