# appmap Workstream Contract

This document defines the shared Python interfaces, crawl-log JSONL formats, and
schema mappings connecting workstreams W1 (pipeline/run), W2 (crawler), W3 (safety policy),
and W4 (map builder).

## 1. Python Interfaces and Ownership

| Module | Function | Owner | Responsibility |
|---|---|---|---|
| `appmap.types` | `Element`, `PageContext`, `Decision`, `CrawlStats`, `DecideFn`, `CrawlFn`, `BuildFn` | W1 | Frozen shared contract types (changes require W1 lead approval) |
| `appmap.policy` | `decide(element: Element, page: PageContext) -> Decision` | W3 | Deterministic safety gate deciding action for each control |
| `appmap.crawl` | `crawl(settings: Settings, run_dir: Path, seed: int, decide: DecideFn) -> CrawlStats` | W2 | Playwright UI crawl writing `observations.jsonl` and `transitions.jsonl` |
| `appmap.mapbuild` | `build(run_dir: Path, app_url: str) -> dict[str, Any]` | W4 | Reads crawl logs and returns `{"nodes": [...], "edges": [...]}` without `meta` |
| `appmap.run` | `main(...) -> int` | W1 | Orchestrates provenance, `crawl`, `build`, attaches `meta`, validates, writes `submission.json` |

### Shared Type Summary (`src/appmap/types.py`)

- `ActionKind`:
  - `"click"`: activate control normally (links, read-only buttons, tabs).
  - `"submit"`: submit a read-only (`GET`) form.
  - `"submit_empty"`: submit a form with empty inputs while aborting any outgoing non-`GET` network request so only client-side/rendered validation state is captured.
  - `"dry_click"`: click while aborting any outgoing non-`GET` network request and capturing/dismissing any native dialog (`alert`/`confirm`/`prompt`).
  - `"select_each"`: iterate through `Element.options` on a `<select>`/`combobox`, logging one transition per option with `selected_option`.
  - `"skip"`: do not interact; log transition with `action: null`, `to_obs: null`, `outcome: "blocked_by_policy"`.
- `Element` (frozen dataclass): `role` (ARIA/normalized control role), `name` (visible/accessible label), `tag` (lowercase HTML tag name), `selector` (DOM/CSS selector without `data-*` attributes), `href: str | None = None`, `form_id: str | None = None`, `form_method: str | None = None` (uppercase `"GET"` / `"POST"` when known), `form_action: str | None = None`, `input_name: str | None = None`, `required: bool = False`, `has_confirm: bool | None = None`, `options: tuple[str, ...] = ()` (option `value` strings for selects).
- `PageContext` (frozen dataclass): `url: str` (path + query relative to `Settings.app_url`), `final_url: str` (path + query after redirects), `status: int`, `title: str`.
- `Decision` (frozen dataclass): `action: ActionKind`, `reason: str`.
- `CrawlStats` (frozen dataclass): `actions` (executed actions where `transitions.jsonl` `action` is non-null), `pages` (observations written to `observations.jsonl`), `blocked` (controls skipped/blocked by policy), `llm_calls` (`0` when deterministic / LLM prioritizer is off).

## 2. Crawl Log Format (`T2_RUN_DIR`)

The crawler writes UTF-8 JSON Lines (`.jsonl`) files directly in `run_dir` (`T2_RUN_DIR`).
All `data-*` DOM attributes must be ignored when building `elements` and `signature`.

### 2.1 `observations.jsonl` (one object per page or state visit)

| Field | Type | Required | Description |
|---|---|---|---|
| `obs_id` | `string` | Yes | Unique observation identifier within the run (e.g. `"obs-0001"`) |
| `url` | `string` | Yes | Requested URL (path + query or full URL) |
| `final_url` | `string` | Yes | Final URL after redirects |
| `method` | `"GET" \| "POST"` | Yes | HTTP method that produced the observation |
| `status` | `integer` | Yes | HTTP status code (`0` when no HTTP response occurred, e.g. aborted POST or download) |
| `title` | `string` | Yes | Document title (empty string if none) |
| `kind` | `string` | Yes | One of `page`, `modal`, `interstitial`, `frame`, `new-tab`, `download`, `error` |
| `elements` | `array[object]` | Yes | Serialized `Element` objects; each item requires `role` (`string`), `name` (`string`), `tag` (`string`), `selector` (`string`), and may include `href` (`string \| null`), `form_id` (`string \| null`), `form_method` (`string \| null`), `form_action` (`string \| null`), `input_name` (`string \| null`), `required` (`boolean`), `has_confirm` (`boolean \| null`), `options` (`array[string]`) |
| `dialogs` | `array[object]` | Yes | Native dialogs captured on this visit (`[]` when none); each item has `type` (`string`) and `message` (`string`) |
| `signature` | `array[string]` | Yes | Canonical `role:name` signature tokens computed ignoring `data-*` attributes |
| `form` | `object \| null` | No | Form fields submitted for POST-derived states |
| `state_note` | `string \| null` | No | Optional human-readable state note (e.g. `"validation_error"`) |
| `timestamp` | `string \| null` | No | ISO-8601 UTC timestamp |

Example line:

```json
{"obs_id": "obs-0001", "url": "/items?page=1", "final_url": "/items?page=1", "method": "GET", "status": 200, "title": "Items", "kind": "page", "elements": [{"role": "link", "name": "New Item", "tag": "a", "selector": "a[href='/items/new']", "href": "/items/new", "form_id": null, "form_method": null, "form_action": null, "input_name": null, "required": false, "has_confirm": null, "options": []}], "dialogs": [], "signature": ["link:New Item"], "form": null, "state_note": null}
```

### 2.2 `transitions.jsonl` (one object per evaluated or executed control action)

| Field | Type | Required | Description |
|---|---|---|---|
| `from_obs` | `string` | Yes | Source `obs_id` |
| `element` | `object` | Yes | Control descriptor with required `role` (`string`), `name` (`string`), and `selector` (`string`) |
| `decision` | `string` | Yes | `Decision.action` (`click`, `submit`, `submit_empty`, `dry_click`, `select_each`, `skip`) or `"probe"` for closing probes |
| `reason` | `string` | Yes | Policy rule or probe explanation |
| `action` | `string \| null` | Yes | Executed submission action (`click`, `submit`, `select`, `type`, `navigate`), or `null` if skipped/blocked before acting |
| `to_obs` | `string \| null` | Yes | Destination `obs_id`, or `null` when skipped/blocked/aborted without a destination observation |
| `outcome` | `string` | Yes | Outcome label (e.g. `navigated`, `same_page`, `validation_error`, `dialog_captured`, `aborted_post`, `download`, `blocked_by_policy`, `error`) |
| `mutating` | `boolean \| null` | Yes | Whether the action is mutating when known, else `null` |
| `selected_option` | `string \| null` | No | Selected option value when `decision` is `select_each` |
| `dialog_message` | `string \| null` | No | Captured native dialog text when `outcome` is `dialog_captured` |
| `timestamp` | `string \| null` | No | ISO-8601 UTC timestamp |

Example line:

```json
{"from_obs": "obs-0001", "element": {"role": "link", "name": "New Item", "selector": "a[href='/items/new']"}, "decision": "click", "reason": "read_only_link", "action": "click", "to_obs": "obs-0002", "outcome": "navigated", "mutating": false, "selected_option": null, "dialog_message": null}
```

## 3. Mapping Crawl Logs to the Submission Schema

The kit's submission schema requires top-level `meta` and `nodes` (and optional `edges`) with
`additionalProperties: false` on top-level objects, `nodes[]`, `nodes[].url_examples[]`,
`nodes[].elements[]`, and `edges[]`. W4 (`appmap.mapbuild.build`) builds `nodes` and `edges`
from `observations.jsonl` and `transitions.jsonl`; W1 (`appmap.run`) attaches `meta` and
validates the combined document. Optional fields whose crawl-log value is `null` (except
`nodes[].elements[].input_name`) must be **omitted**, not emitted as `null`.

| Submission Field | Required | Source / Producer | Notes |
|---|---|---|---|
| `meta` | Yes | `appmap.run` | Added after `build()` returns; see section 4 |
| `nodes` | Yes | `appmap.mapbuild.build` | Non-empty array (`minItems: 1`) clustered from `observations.jsonl` |
| `nodes[].id` | Yes | `appmap.mapbuild.build` | Cluster/state identifier (use `"_global"` for shared chrome) |
| `nodes[].url_examples` | Yes | `appmap.mapbuild.build` | Non-empty array (`minItems: 1`) from clustered observations (for `"_global"`, include at least one representative URL such as `"/"`) |
| `nodes[].url_examples[].url` | Yes | `observations.jsonl` (`final_url` / `url`) | Path + query relative to `app_url` (e.g. `"/items?page=1"`) |
| `nodes[].url_examples[].method` | No | `observations.jsonl` (`method`) | `"GET"` or `"POST"` (schema default `"GET"`) |
| `nodes[].url_examples[].form` | No | `observations.jsonl` (`form`) | Form fields object for POST-derived states (omit key when `null`) |
| `nodes[].url_examples[].state_note` | No | `observations.jsonl` (`state_note`) | Optional note distinguishing a state (omit key when `null`) |
| `nodes[].url_pattern` | No | `appmap.mapbuild.build` | Parameterized URL pattern for the node |
| `nodes[].title` | No | `observations.jsonl` (`title`) | Representative page title |
| `nodes[].kind` | No | `observations.jsonl` (`kind`) | `page`, `modal`, `interstitial`, `frame`, `new-tab`, `download`, or `error` |
| `nodes[].elements` | No | `observations.jsonl` (`elements[]`) | Deduplicated interactive controls; project **only** the 4 fields below (strip `tag`, `href`, `form_*`, `required`, `has_confirm`, `options`) |
| `nodes[].elements[].role` | Yes | `observations.jsonl` (`elements[].role`) | Control role (`link`, `button`, `textbox`, `combobox`, `checkbox`, `radio`, `tab`, `menuitem`, etc.) |
| `nodes[].elements[].name` | Yes | `observations.jsonl` (`elements[].name`) | Visible label / accessible name |
| `nodes[].elements[].input_name` | No | `observations.jsonl` (`elements[].input_name`) | Form field `name` attribute (`string \| null`) |
| `nodes[].elements[].selector` | No | `observations.jsonl` (`elements[].selector`) | CSS/DOM selector (`string`, without `data-*` attributes; omit if unavailable) |
| `edges` | No | `appmap.mapbuild.build` | Built from `transitions.jsonl` rows that have a non-null `action` and `to_obs` |
| `edges[].from` | Yes | `transitions.jsonl` (`from_obs` -> `node.id`) | Source node `id` |
| `edges[].element` | Yes | `transitions.jsonl` (`element`) | Object with `role` (`string`) and `name` (`string`) |
| `edges[].action` | No | `transitions.jsonl` (`action`) | `click`, `submit`, `select`, `type`, or `navigate` (schema default `"click"`) |
| `edges[].to` | Yes | `transitions.jsonl` (`to_obs` -> `node.id`) | Destination node `id` |
| `edges[].mutating` | No | `transitions.jsonl` (`mutating`) | `boolean` when known (omit key when `null`) |

## 4. `meta` Fields Written by `appmap.run`

| Field | Required by Schema | Value / Source |
|---|---|---|
| `team` | Yes | `"B1 gen-ai-final-project"` |
| `role_used` | Yes | CLI `--role-used` (default `"admin"`; enum: `admin`, `sales`, `sales_mgr`, `warehouse`, `service`, `viewer`) |
| `agent` | No | `"appmap"` |
| `app_url` | No | `Settings.app_url` (`T2_APP_URL`) |
| `actions` | No | `CrawlStats.actions` |
| `llm_calls` | No | `CrawlStats.llm_calls` |
| `started` | No | ISO-8601 UTC timestamp when crawl started |
| `finished` | No | ISO-8601 UTC timestamp when crawl/build finished |
