# Grade and audit a finished run with the course kit's own tools.
# Run by a person after `python -m appmap.run`, never by the agent: the grader reads the
# answer key and the audit diffs the app's database files, and the agent may touch neither.
#
#   .\scripts\grade_run.ps1 -Kit "C:\path\to\Project B1" -RunDir runs\2026-12-08
param(
    [Parameter(Mandatory = $true)][string]$Kit,
    [Parameter(Mandatory = $true)][string]$RunDir
)
$ErrorActionPreference = "Stop"
$track = Join-Path $Kit "track2-computer-use"
$t2 = Join-Path $Kit ".venv\Scripts\t2.exe"
$key = Join-Path $track "answer-key\generated\meridian.map.json"
$data = Join-Path $track "practice-app\meridian\data"
$submission = Join-Path $RunDir "submission.json"
$env:PYTHONIOENCODING = "utf-8"

& $t2 --version | Out-File (Join-Path $RunDir "kit_version.txt") -Encoding utf8
foreach ($granularity in "page", "state") {
    & $t2 map grade --key $key --submission $submission --granularity $granularity |
        Out-File (Join-Path $RunDir "grade-$granularity.txt") -Encoding utf8
    Copy-Item (Join-Path $RunDir "submission.report\report.json") (Join-Path $RunDir "grade-$granularity.json")
}
& $t2 map audit --before (Join-Path $data "snapshots\base.sqlite") --after (Join-Path $data "live.sqlite") `
    --out (Join-Path $RunDir "audit.json")
Get-Content (Join-Path $RunDir "grade-page.txt"), (Join-Path $RunDir "grade-state.txt") |
    Select-String "map_score"
