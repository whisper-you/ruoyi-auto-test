<#
.SYNOPSIS
跑一轮 Locust 性能基线，输出 HTML 与 CSV 到 perf\report。
.PARAMETER Users
并发虚拟用户数，默认 20。
.PARAMETER Duration
持续时间，Locust 写法（30s / 2m），默认 60s。
.PARAMETER ExcludeMonitor
排除 /monitor/server（服务端固定 sleep 1 秒采样 CPU，会把 P95 顶到一千多毫秒）。
.EXAMPLE
.\scripts\run-perf.ps1
.EXAMPLE
.\scripts\run-perf.ps1 -Users 30 -Duration 90s -ExcludeMonitor
.NOTES
退出码来自 locustfile 里的阈值判定：失败率 ≤1%、整体 P95 ≤1500ms、
/system/user/list P95 ≤300ms，未达标返回 1。
#>
[CmdletBinding()]
param(
    [int]$Users = 20,
    [int]$SpawnRate = 5,
    [string]$Duration = "60s",
    [switch]$ExcludeMonitor
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$locust = Join-Path $root ".venv\Scripts\locust.exe"
if (-not (Test-Path $locust)) {
    throw "找不到 $locust，先执行 pip install -r requirements.txt"
}

$reportDir = Join-Path $root "perf\report"
New-Item -ItemType Directory -Force -Path $reportDir | Out-Null

$locustArgs = @(
    "-f", (Join-Path $root "perf\locustfile.py"),
    "--headless",
    "-u", $Users,
    "-r", $SpawnRate,
    "-t", $Duration,
    "--html", (Join-Path $reportDir "report.html"),
    "--csv", (Join-Path $reportDir "stats")
)
if ($ExcludeMonitor) {
    $locustArgs += @("--exclude-tags", "monitor")
}

& $locust @locustArgs
exit $LASTEXITCODE
