"""Deterministic, fail-closed safety policy for crawler interactions.

The crawler is responsible for enforcing the returned decision (including
aborting every non-GET request).  This module only classifies controls; it
never touches the browser or the network.
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import unquote, urlsplit

from appmap.types import Decision, Element, PageContext

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_CAMEL_BOUNDARY_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")

# Checked against control metadata used by the policy.
# The architecture document permits tightening the kit's minimum safety rules.
_DESTRUCTIVE_TERMS = (
    "archive",
    "cancel",
    "close",
    "deactivate",
    "delete",
    "destroy",
    "disable",
    "discard",
    "erase",
    "purge",
    "reject",
    "remove",
    "revoke",
    "terminate",
    "void",
)
_LOGOUT_TERMS = (
    "end session",
    "log off",
    "log out",
    "logoff",
    "logout",
    "sign out",
    "signout",
)
_READ_ONLY_GET_TERMS = (
    "apply",
    "back",
    "download",
    "export",
    "filter",
    "find",
    "go",
    "next",
    "previous",
    "print",
    "refresh",
    "run",
    "search",
    "show",
    "sort",
    "view",
)
_SAFE_NAVIGATION_SCHEMES = frozenset({"", "http", "https"})


def _normalized(value: str) -> str:
    """Return decoded, Unicode-normalized, lowercase semantic tokens."""
    decoded = value
    # A small fixed bound handles ordinary and double encoding without making
    # adversarial input expensive to classify.
    for _ in range(3):
        next_value = unquote(decoded)
        if next_value == decoded:
            break
        decoded = next_value
    compatible = unicodedata.normalize("NFKC", decoded)
    visible = "".join(char for char in compatible if unicodedata.category(char) != "Cf")
    separated = _CAMEL_BOUNDARY_RE.sub(" ", visible)
    return " ".join(_TOKEN_RE.findall(separated.casefold()))


def _control_text(element: Element) -> str:
    """Collect the semantic surfaces that can reveal an unsafe control."""
    values = (
        element.name,
        element.href or "",
        element.form_id or "",
        element.form_action or "",
        element.input_name or "",
        element.selector,
        *element.options,
    )
    return _normalized(" ".join(values))


def _contains_term(text: str, terms: tuple[str, ...]) -> bool:
    padded = f" {text} "
    return any(f" {_normalized(term)} " in padded for term in terms)


def _is_submit_control(element: Element) -> bool:
    return element.role.strip().casefold() in {"button", "submit"} or (
        element.tag.strip().casefold() == "button"
    )


def _is_select_control(element: Element) -> bool:
    return element.tag.strip().casefold() == "select" or (
        element.role.strip().casefold() in {"combobox", "listbox"}
    )


def _has_unsafe_navigation_scheme(target: str) -> bool:
    try:
        scheme = urlsplit(target.strip()).scheme.casefold()
    except ValueError:
        return True
    return scheme not in _SAFE_NAVIGATION_SCHEMES


def decide(element: Element, page: PageContext) -> Decision:
    """Classify one control using the documented first-match-wins rules.

    ``page`` is intentionally part of the shared contract even though the
    current rules need only control metadata.  Unknown controls fail closed.
    """
    del page

    text = _control_text(element)
    method = (element.form_method or "").strip().upper()

    # Rule 1: a destructive signal overrides every otherwise-safe action.
    if _contains_term(text, _DESTRUCTIVE_TERMS):
        return Decision(action="skip", reason="destructive_control")

    # Logout is reserved for W2's explicit closing probe.
    if _contains_term(text, _LOGOUT_TERMS):
        return Decision(action="skip", reason="logout_deferred")

    if element.href and _has_unsafe_navigation_scheme(element.href):
        return Decision(action="skip", reason="unsafe_link_scheme")
    if element.form_action and _has_unsafe_navigation_scheme(element.form_action):
        return Decision(action="skip", reason="unsafe_form_action_scheme")

    # Rules 2-3: POSTs are never allowed through to the server.  W2 performs
    # these decisions with non-GET request interception enabled.
    if method == "POST":
        if not _is_submit_control(element):
            return Decision(action="skip", reason="unsafe_post")
        if element.has_confirm is True:
            return Decision(action="dry_click", reason="confirmed_post_dry_click")
        if element.required:
            return Decision(action="submit_empty", reason="post_validation_probe")
        return Decision(action="skip", reason="unsafe_post")

    # The crawler contract only permits GET navigation.  Unknown and mutating
    # HTTP methods fail closed even if the control otherwise resembles a link.
    if method and method != "GET":
        return Decision(action="skip", reason="unsupported_http_method")

    # Rule 4: only known read-only GET submissions are activated.
    if method == "GET" and _is_submit_control(element):
        if _contains_term(text, _READ_ONLY_GET_TERMS):
            return Decision(action="submit", reason="read_only_get_submit")
        return Decision(action="skip", reason="unknown_get_submit")

    # Rule 5: enumerate filters and auto-submitting dropdowns, except POST
    # controls (handled above).  Network interception remains W2's backstop.
    if element.options and _is_select_control(element):
        return Decision(action="select_each", reason="read_only_select")

    # Rule 6: W2 separately enforces same-origin navigation and crawl order.
    if element.href and (
        element.role.strip().casefold() == "link"
        or element.tag.strip().casefold() == "a"
    ):
        return Decision(action="click", reason="read_only_link")

    return Decision(action="skip", reason="unsupported_control")
