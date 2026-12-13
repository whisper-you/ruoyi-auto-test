<#
.SYNOPSIS
停止本机若依测试环境里的后端/前端进程。
.PARAMETER WithDocker
连 MySQL/Redis 容器一起停。
#>
[CmdletBinding()]
param(
    [switch]$WithDocker
)

$stopped = $false

$backend = Get-CimInstance Win32_Process |
    Where-Object { $_.Name -eq "java.exe" -and $_.CommandLine -match "ruoyi-admin\.jar" }
foreach ($p in $backend) {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    $stopped = $true
}

$frontend = Get-CimInstance Win32_Process |
    Where-Object { $_.Name -eq "node.exe" -and $_.CommandLine -match "RuoYi-Vue3" }
foreach ($p in $frontend) {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    $stopped = $true
}

if ($stopped) {
    Write-Host "已停止后端/前端进程。"
} else {
    Write-Host "没有发现运行中的后端或前端进程。"
}

if ($WithDocker) {
    docker stop ruoyi-mysql ruoyi-redis *> $null
    Write-Host "已停止 MySQL/Redis 容器。"
}
