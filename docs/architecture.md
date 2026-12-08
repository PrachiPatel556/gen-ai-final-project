# Architecture

![appmap architecture](architecture.png)

Source: [architecture.svg](architecture.svg). To regenerate the PNG after editing it, run
`scripts/render_diagram.ps1`.

The diagram shows the claims; this page holds the detail behind them. Every course-kit
detail here was checked against the starter kit (t2harness 0.1.0).

## Inputs

The agent reads only four environment variables: `T2_APP_URL`, `T2_USERNAME`,
`T2_PASSWORD`, `T2_RUN_DIR`. The person running it also passes `--app-snapshot <id>`,
which is written to `metadata.json` for traceability and is never used by the agent.
`meridian reset` restores the snapshot named `base`, so a reported run passes
`--app-snapshot base`.
The password is never accepted on the command line, and `provenance.redact_argv`
scrubs it from the recorded command line if it is typed there anyway.

## Stage 1: Crawl (W2), with the safety gate (W3)

Log in, then crawl breadth-first with a fixed seed, taking unseen URL patterns first.
Record one observation per page and one transition per action.

Every action goes through `policy.decide()`. Rules are checked top to bottom; the first
match wins. The kit's guidance is the floor: we may tighten it, never loosen it.

| # | Control | Our policy |
|---|---|---|
| 1 | Destructive verb (delete, void, cancel, close, deactivate, remove, archive, reject and similar) | Never clicked or submitted; logged as `blocked_by_policy` |
| 2 | POST button with a confirm or alert | Dry-click only: every non-GET request is aborted and the dialog is dismissed after its text is captured |
| 3 | Unknown POST form | Empty submit only if it has a required field or client-side validation. The outgoing POST is still aborted, so nothing reaches the server: only the validation the browser shows is recorded. Otherwise `blocked_by_policy` |
| 4 | Read-only submit (search, run, next, export) on a GET form | Submit |
| 5 | GET filter form or auto-submitting dropdown | Once per option |
| 6 | Links | Follow, unseen URL patterns first |
| 7 | Downloads and iframes | Downloads captured and discarded; iframes read in place; never leave the app |
| – | Logout link | Skipped during the crawl; used only in the closing probes |

Modal **Close** buttons count as destructive (rule 1), so modals are dismissed with
Escape or by navigating back instead.

**Closing probes**, in order: a nonexistent URL (error page), a wrong-password login in a
fresh browser context with a fixed dummy password, then logout. The opening login and these
closing login/logout probes are the only non-GET requests the agent lets through.

**Optional LLM prioritizer:** may reorder the crawl frontier only. It never decides
whether an action is safe, and it is off in every reported run.

## Crawl log

Written to `T2_RUN_DIR`, read by Stage 2:

- `observations.jsonl`: one line per page visit (url, final_url, status, title, elements, dialogs, signature)
- `transitions.jsonl`: one line per action (from_obs, action, to_obs, outcome)

## Stage 2: Map (W4)

1. Group pages by URL pattern.
2. Cluster states by element signature. Every `data-*` attribute is ignored, so hint
   attributes can't leak in even if hints are accidentally on.
3. Put the shared header and footer in one `_global` node.
4. Query strings: `?sort=` merges states; `?tab=`, `?modal=` and `status=` split them.
5. Validate against the kit's submission schema
   (`track2-computer-use/harness/schemas/submission.schema.json`) and write `submission.json`.

## Stage 3: Grade and audit (run by a person)

`appmap.run` stops once `submission.json` is written. A person then runs
`scripts/grade_run.ps1 -Kit <kit folder> -RunDir <run folder>`, which calls the kit's own
tools. They are kept out of `appmap.run` because the grader reads the answer key and the
audit reads the app's database files, and the agent's code may touch neither.

- `t2 map grade --key … --submission … --granularity page|state` scores the map against
  the answer key: page and state `map_score`, page, element and transition recall, over-
  and under-splits. W5 turns these into the coverage report.
- `t2 map audit --before base.sqlite --after live.sqlite` diffs every table of the app's
  database before and after the crawl. **It must report 0 side effects**, or the safety
  section of the grade is 0.

The script saves the scores, the audit and `t2 --version` into the run folder. They are
never fed back into the crawl.

## Reproducible result (W1)

Each run folder holds `metadata.json` (seed, snapshot id, kit version, browser version,
redacted command line, source file hashes), `dependencies.txt`, the crawl log,
`submission.json`, and the grade and audit output from `scripts/grade_run.ps1`. Before a run is reported,
`provenance.find_secret()` must find no copy of the password in it (raw, URL-encoded,
JSON-escaped or inside zip files). The run is then copied to `results/<date>/` and
committed. The README gives the one command that reproduces it.

## Off limits to the agent

Port 5051 (control plane), the app's database, the answer key, and the hint attributes
`data-page` / `data-mid`. `tests/test_forbidden_sources.py` fails the build if our code
names any of them. Resetting the app is done by a person with `meridian reset` before each
reported run; the agent never resets anything. Only the kit's own tools touch these, and
only when a person runs them.

## What read-only crawling can't reach

States that only exist after data changes (for example a closed record), multi-step
wizards that need valid input, other users' roles, and screens behind MFA or SSO.
These are written up in report section 4.
