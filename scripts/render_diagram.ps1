# Render docs/architecture.svg to docs/architecture.png (2x scale) with headless Edge.
$docs = Join-Path $PSScriptRoot "..\docs" | Resolve-Path
$svg = Join-Path $docs "architecture.svg"
$png = Join-Path $docs "architecture.png"
$edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
$url = "file:///" + ($svg -replace "\\", "/")
& $edge --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 `
    --window-size=1600,900 "--screenshot=$png" $url 2>$null | Out-Null
Get-Item $png | Select-Object Name, Length, LastWriteTime
