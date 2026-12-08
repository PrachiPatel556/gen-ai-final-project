# appmap: Autonomous Application Mapping (Project B1)

Maps an unfamiliar web app through its UI only: Playwright crawl, then state
inference, then a JSON map graded with the course kit (`t2 map grade`, `t2 map audit`).

## Inputs

The agent reads only these environment variables:

| Variable | Meaning |
|---|---|
| `T2_APP_URL` | App base URL, e.g. `http://127.0.0.1:5050` |
| `T2_USERNAME` / `T2_PASSWORD` | The one login |
| `T2_RUN_DIR` | Where observations, the map and run metadata are written |

## Setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m mypy
```

## Reproduce a reported score

1. Reset Meridian with the kit's CLI (`meridian reset`, from the kit's folder). It restores
   the snapshot named `base`.
2. Set the four inputs and run one command. Never pass the password as an argument.

```powershell
$env:T2_APP_URL  = "http://127.0.0.1:5050"
$env:T2_USERNAME = "<username from the kit>"
$env:T2_PASSWORD = "<password from the kit>"
$env:T2_RUN_DIR  = "runs\<date>"
.\.venv\Scripts\python.exe -m appmap.run --app-snapshot base
```

3. Grade and audit the run with the kit's own tools. A person runs this, not the agent,
   because the grader reads the answer key and the audit reads the app's database:

```powershell
.\scripts\grade_run.ps1 -Kit "<kit folder>\Project B1" -RunDir runs\<date>
```

The run folder then holds `metadata.json`, `submission.json`, the page and state grades,
`audit.json` and the kit version. (`appmap.run` is built on Day 1; see the team plan in our
shared Google Doc.)

## Layout

```text
src/appmap/settings.py    T2_* inputs (credentials only from env, never CLI args);
                          secret-free env for the t2 subprocess
src/appmap/provenance.py  run metadata (seed, app snapshot, kit version, browser version,
                          redacted command line, source hashes, pip freeze),
                          atomic writes, exclusive run lock, find_secret leak check
scripts/grade_run.ps1     person-run grade and audit with the kit's t2 tools
scripts/report_pdf.py     report styling, tables and diagram primitives
tests/                    pytest suite incl. forbidden-source guard (mypy strict)
```

Keep the course kit and its answer key **outside** this repo.

`runs/` holds local crawl output and is git-ignored. To report a run, first confirm
`provenance.find_secret(run_dir, password)` returns nothing, then copy it into
`results/<date>/` so its evidence is committed byte-for-byte (see `.gitattributes`).
Playwright traces and HAR files can record typed passwords and are git-ignored.

## Origin

Project setup, the run-record/provenance code and the report helpers are adapted
from our Group Project 2 (Juniper). Its LLM providers, MCP client and RAG server
were deliberately not carried over: B1 needs a deterministic, side-effect-free
crawler, not a model choosing what to click.
