"""Contract tests for shared types, workstream signatures, and docs/contract.md."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import FrozenInstanceError
import inspect
import json
from pathlib import Path
import re
from typing import Any

import pytest

from appmap import crawl, mapbuild, policy
from appmap.types import BuildFn, CrawlFn, CrawlStats, DecideFn, Decision, Element, PageContext

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_MD = REPO_ROOT / "docs" / "contract.md"


def test_element_defaults_and_frozen() -> None:
    el = Element(role="link", name="Items", tag="a", selector="a[href='/items']")
    assert el.href is None
    assert el.form_id is None
    assert el.form_method is None
    assert el.form_action is None
    assert el.input_name is None
    assert el.required is False
    assert el.has_confirm is None
    assert el.options == ()
    with pytest.raises(FrozenInstanceError):
        el.name = "Changed"  # type: ignore[misc]


def test_other_contract_dataclasses_are_frozen() -> None:
    page = PageContext(url="/items", final_url="/items", status=200, title="Items")
    decision = Decision(action="click", reason="read_only_link")
    stats = CrawlStats(actions=3, pages=2, blocked=1, llm_calls=0)

    with pytest.raises(FrozenInstanceError):
        page.status = 404  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        decision.action = "skip"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        stats.actions = 9  # type: ignore[misc]


def _assert_contract_signature(fn: Callable[..., Any], expected: list[str]) -> None:
    params = list(inspect.signature(fn).parameters.values())
    assert [p.name for p in params[: len(expected)]] == expected
    for p in params[: len(expected)]:
        assert p.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        )
    for extra in params[len(expected) :]:
        assert extra.default is not inspect.Parameter.empty or extra.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        )


def test_workstream_function_signatures() -> None:
    decide_fn: DecideFn = policy.decide
    crawl_fn: CrawlFn = crawl.crawl
    build_fn: BuildFn = mapbuild.build
    assert callable(decide_fn)
    assert callable(crawl_fn)
    assert callable(build_fn)

    _assert_contract_signature(policy.decide, ["element", "page"])
    _assert_contract_signature(crawl.crawl, ["settings", "run_dir", "seed", "decide"])
    _assert_contract_signature(mapbuild.build, ["run_dir", "app_url"])


def test_contract_doc_covers_required_fields_and_valid_examples() -> None:
    text = CONTRACT_MD.read_text(encoding="utf-8")
    required_fields = (
        "meta",
        "nodes",
        "team",
        "role_used",
        "id",
        "url_examples",
        "url",
        "role",
        "name",
        "from",
        "element",
        "to",
    )
    for field in required_fields:
        assert re.search(rf"\b{re.escape(field)}\b", text), f"Missing {field!r} in contract.md"

    json_blocks = re.findall(r"```json\s*\n(.+?)\n```", text, flags=re.DOTALL)
    assert len(json_blocks) >= 2
    obs = json.loads(json_blocks[0])
    trans = json.loads(json_blocks[1])
    assert obs["obs_id"] == "obs-0001"
    assert {
        "obs_id",
        "url",
        "final_url",
        "method",
        "status",
        "title",
        "kind",
        "elements",
        "dialogs",
        "signature",
    } <= obs.keys()
    assert trans["from_obs"] == "obs-0001"
    assert {
        "from_obs",
        "element",
        "decision",
        "reason",
        "action",
        "to_obs",
        "outcome",
        "mutating",
    } <= trans.keys()
