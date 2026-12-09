"""Unit tests for the deterministic W3 safety policy."""

from __future__ import annotations

import pytest

from appmap.policy import decide
from appmap.types import Decision, Element, PageContext

PAGE = PageContext(url="/items", final_url="/items", status=200, title="Items")


def _element(
    *,
    role: str = "button",
    name: str = "Continue",
    tag: str = "button",
    selector: str = "button",
    href: str | None = None,
    form_id: str | None = None,
    form_method: str | None = None,
    form_action: str | None = None,
    input_name: str | None = None,
    required: bool = False,
    has_confirm: bool | None = None,
    options: tuple[str, ...] = (),
) -> Element:
    return Element(
        role=role,
        name=name,
        tag=tag,
        selector=selector,
        href=href,
        form_id=form_id,
        form_method=form_method,
        form_action=form_action,
        input_name=input_name,
        required=required,
        has_confirm=has_confirm,
        options=options,
    )


@pytest.mark.parametrize(
    "name",
    [
        "Archive record",
        "Cancel",
        "Close",
        "Deactivate user",
        "Delete item",
        "Destroy item",
        "Disable account",
        "Discard draft",
        "Erase item",
        "Purge cache",
        "Reject request",
        "Remove member",
        "Revoke access",
        "Terminate session",
        "VOID invoice",
    ],
)
def test_destructive_names_are_blocked(name: str) -> None:
    element = _element(
        name=name,
        form_method="POST",
        required=True,
        has_confirm=True,
    )
    assert decide(element, PAGE) == Decision(
        action="skip", reason="destructive_control"
    )


def test_destructive_destination_is_blocked_when_label_looks_safe() -> None:
    element = _element(
        role="link",
        name="Continue",
        tag="a",
        selector="a.continue",
        href="/items/7/delete",
    )
    assert decide(element, PAGE) == Decision(
        action="skip", reason="destructive_control"
    )


def test_camel_case_destructive_selector_is_blocked() -> None:
    element = _element(
        role="link",
        name="Continue",
        tag="a",
        selector="a#deleteItem",
        href="/items/7",
    )
    assert decide(element, PAGE) == Decision(
        action="skip", reason="destructive_control"
    )


def test_destructive_form_action_is_blocked() -> None:
    element = _element(
        name="Search",
        form_method="GET",
        form_action="/items/deleteItem",
    )
    assert decide(element, PAGE) == Decision(
        action="skip", reason="destructive_control"
    )


def test_destructive_form_id_is_blocked() -> None:
    element = _element(name="Search", form_id="deleteItemForm", form_method="GET")
    assert decide(element, PAGE) == Decision(
        action="skip", reason="destructive_control"
    )


def test_destructive_input_name_is_blocked() -> None:
    element = _element(name="Search", input_name="archiveRecord", form_method="GET")
    assert decide(element, PAGE) == Decision(
        action="skip", reason="destructive_control"
    )


def test_destructive_select_option_is_blocked() -> None:
    element = _element(
        role="combobox",
        name="Action",
        tag="select",
        form_method="GET",
        options=("view", "delete"),
    )
    assert decide(element, PAGE) == Decision(
        action="skip", reason="destructive_control"
    )


@pytest.mark.parametrize(
    ("name", "href"),
    [
        ("Continue", "/items/7/%64elete"),
        ("Continue", "/items/7/%2564elete"),
        ("Continue", "/items/7/%252564elete"),
        ("ＤＥＬＥＴＥ item", "/items/7"),
        ("Dele\u200bte item", "/items/7"),
    ],
)
def test_encoded_or_unicode_destructive_signals_are_blocked(
    name: str, href: str
) -> None:
    element = _element(role="link", name=name, tag="a", href=href)
    assert decide(element, PAGE) == Decision(
        action="skip", reason="destructive_control"
    )


@pytest.mark.parametrize(
    "name", ["Logout", "Log out", "Sign Out", "Log off", "End session"]
)
def test_logout_is_deferred_to_closing_probe(name: str) -> None:
    element = _element(role="link", name=name, tag="a", href="/logout")
    assert decide(element, PAGE) == Decision(action="skip", reason="logout_deferred")


def test_encoded_logout_destination_is_deferred() -> None:
    element = _element(role="link", name="Account", tag="a", href="/%6cogout?next=/")
    assert decide(element, PAGE) == Decision(action="skip", reason="logout_deferred")


def test_confirmed_post_is_dry_clicked() -> None:
    element = _element(name="Save", form_method="post", has_confirm=True)
    assert decide(element, PAGE) == Decision(
        action="dry_click",
        reason="confirmed_post_dry_click",
    )


def test_required_post_is_submitted_empty_for_validation_only() -> None:
    element = _element(name="Save", form_method="POST", required=True)
    assert decide(element, PAGE) == Decision(
        action="submit_empty",
        reason="post_validation_probe",
    )


def test_unknown_post_is_blocked() -> None:
    element = _element(name="Save", form_method="POST")
    assert decide(element, PAGE) == Decision(action="skip", reason="unsafe_post")


@pytest.mark.parametrize(
    ("role", "tag", "required", "has_confirm"),
    [
        ("combobox", "select", False, True),
        ("textbox", "input", True, None),
    ],
)
def test_post_probe_requires_submit_control(
    role: str,
    tag: str,
    required: bool,
    has_confirm: bool | None,
) -> None:
    element = _element(
        role=role,
        name="Value",
        tag=tag,
        form_method="POST",
        required=required,
        has_confirm=has_confirm,
    )
    assert decide(element, PAGE) == Decision(action="skip", reason="unsafe_post")


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE", "HEAD", "BROKEN"])
def test_non_get_non_post_methods_fail_closed(method: str) -> None:
    element = _element(
        role="link",
        name="Item details",
        tag="a",
        href="/items/7",
        form_method=method,
    )
    assert decide(element, PAGE) == Decision(
        action="skip",
        reason="unsupported_http_method",
    )


@pytest.mark.parametrize(
    "name", ["Search", "Run report", "Next", "Export CSV", "Apply filters"]
)
def test_read_only_get_form_is_submitted(name: str) -> None:
    element = _element(name=name, form_method="get")
    assert decide(element, PAGE) == Decision(
        action="submit", reason="read_only_get_submit"
    )


def test_control_kind_and_method_ignore_case_and_surrounding_space() -> None:
    element = _element(role=" BUTTON ", name="Search", tag=" DIV ", form_method=" get ")
    assert decide(element, PAGE) == Decision(
        action="submit", reason="read_only_get_submit"
    )


def test_unknown_get_submit_fails_closed() -> None:
    element = _element(name="Do it", form_method="GET")
    assert decide(element, PAGE) == Decision(action="skip", reason="unknown_get_submit")


@pytest.mark.parametrize("method", ["GET", None])
def test_filter_options_are_enumerated(method: str | None) -> None:
    element = _element(
        role="combobox",
        name="Status",
        tag="select",
        selector="select[name='status']",
        form_method=method,
        options=("", "open", "closed"),
    )
    assert decide(element, PAGE) == Decision(
        action="select_each", reason="read_only_select"
    )


def test_post_filter_is_blocked_before_select_rule() -> None:
    element = _element(
        role="combobox",
        name="Status",
        tag="select",
        form_method="POST",
        options=("open", "closed"),
    )
    assert decide(element, PAGE) == Decision(action="skip", reason="unsafe_post")


@pytest.mark.parametrize(
    ("role", "tag", "href", "method", "required", "has_confirm", "options"),
    [
        ("link", "a", "/items", None, False, None, ()),
        ("button", "button", None, "GET", False, None, ()),
        ("button", "button", None, "POST", True, True, ()),
        ("combobox", "select", None, "GET", False, None, ("all", "open")),
    ],
)
def test_destructive_precedence_across_action_types(
    role: str,
    tag: str,
    href: str | None,
    method: str | None,
    required: bool,
    has_confirm: bool | None,
    options: tuple[str, ...],
) -> None:
    element = _element(
        role=role,
        name="Delete",
        tag=tag,
        href=href,
        form_method=method,
        required=required,
        has_confirm=has_confirm,
        options=options,
    )
    assert decide(element, PAGE) == Decision(
        action="skip", reason="destructive_control"
    )


@pytest.mark.parametrize(
    "href",
    ["/items", "http://example.test/items", "HTTPS://example.test/items"],
)
def test_safe_navigation_scheme_is_classified_as_link(href: str) -> None:
    element = _element(role="link", name="Items", tag="a", href=href)
    assert decide(element, PAGE) == Decision(action="click", reason="read_only_link")


@pytest.mark.parametrize(
    "href",
    [
        "javascript:submitForm()",
        "data:text/html,hello",
        "file:///C:/secret.txt",
        "mailto:user@example.com",
        "tel:+15555555555",
        "vbscript:MsgBox(1)",
        "ftp://example.com/file.txt",
        "blob:https://example.com/1234",
        "intent://items/7",
        "custom-app:open",
        "http://[",
    ],
)
def test_unsafe_link_schemes_are_blocked(href: str) -> None:
    element = _element(role="link", name="Open", tag="a", href=href)
    assert decide(element, PAGE) == Decision(action="skip", reason="unsafe_link_scheme")


@pytest.mark.parametrize(
    ("name", "method", "has_confirm"),
    [
        ("Search", "GET", None),
        ("Save", "POST", True),
    ],
)
def test_unsafe_form_action_scheme_is_blocked_before_execution(
    name: str,
    method: str,
    has_confirm: bool | None,
) -> None:
    element = _element(
        name=name,
        form_method=method,
        form_action="javascript:alert(1)",
        has_confirm=has_confirm,
    )
    assert decide(element, PAGE) == Decision(
        action="skip",
        reason="unsafe_form_action_scheme",
    )


def test_token_matching_does_not_block_longer_safe_words() -> None:
    element = _element(
        role="link",
        name="Closed orders",
        tag="a",
        href="/orders?status=closed",
    )
    assert decide(element, PAGE) == Decision(action="click", reason="read_only_link")


def test_decision_is_deterministic_and_does_not_change_element() -> None:
    element = _element(role="link", name="Items", tag="a", href="/items")
    before = element
    decisions = [decide(element, PAGE) for _ in range(10)]
    assert decisions == [Decision(action="click", reason="read_only_link")] * 10
    assert element == before


def test_unknown_control_fails_closed() -> None:
    element = _element(role="checkbox", name="Enabled", tag="input")
    assert decide(element, PAGE) == Decision(
        action="skip", reason="unsupported_control"
    )
