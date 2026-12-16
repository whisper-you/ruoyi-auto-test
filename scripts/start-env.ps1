<#
.SYNOPSIS
启动本机若依测试环境：MySQL/Redis 容器 -> 后端 jar。
.PARAMETER WithFrontend
同时启动 RuoYi-Vue3 的 Vite dev server（端口 80）。
.NOTES
容器用首次创建时的名字 ruoyi-mysql / ruoyi-redis；容器 restart=no，Docker 重启后需要本脚本拉起。
#>
[CmdletBinding()]
param(
    [switch]$WithFrontend
)

$ErrorActionPreference = "Stop"
$RuoYiRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\ruoyi")).Path

function Wait-Http([string]$Url, [int]$Seconds = 60) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            if ((Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200) {
                return $true
            }
        } catch {
        }
        Start-Sleep -Seconds 2
    }
    return $false
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Docker 引擎不可用，请先启动 Docker Desktop。"
}

$existing = @(docker ps -a --format "{{.Names}}")
foreach ($name in @("ruoyi-mysql", "ruoyi-redis")) {
    if ($existing -notcontains $name) {
        throw "找不到容器 $name，请按 README 首次创建 MySQL/Redis 容器。"
    }
    docker start $name *> $null
}
Write-Host "MySQL/Redis 容器已启动，等待就绪..."

$deadline = (Get-Date).AddSeconds(60)
# 探测期间容忍 stderr：$ErrorActionPreference = "Stop" 会把原生命令的 stderr 当成终止错误，
# MySQL 还没起完时脚本会直接崩掉而不是重试。另外主机参数必须加引号，
# 否则 PowerShell 会把 -h127.0.0.1 截断成 -h127。
$ErrorActionPreference = 'Continue'
do {
    # 密码走 MYSQL_PWD 而不是 -p：-p 会把「command line interface can be insecure」写到 stderr
    docker exec -e MYSQL_PWD=123456 ruoyi-mysql mysqladmin ping '-h127.0.0.1' -uroot *> $null
    $mysqlReady = ($LASTEXITCODE -eq 0)
    if (-not $mysqlReady) { Start-Sleep -Seconds 2 }
} while (-not $mysqlReady -and (Get-Date) -lt $deadline)
$ErrorActionPreference = 'Stop'
if (-not $mysqlReady) { throw "MySQL 60 秒内未就绪。" }

$redisPong = docker exec ruoyi-redis redis-cli ping
if ($redisPong -notmatch "PONG") { throw "Redis 未就绪。" }

$jar = Join-Path $RuoYiRoot "RuoYi-Vue\ruoyi-admin\target\ruoyi-admin.jar"
if (-not (Test-Path $jar)) {
    throw "找不到后端 jar：$jar，请先在 RuoYi-Vue 下执行 mvn -DskipTests package。"
}

if (Wait-Http "http://localhost:8080/captchaImage" 2) {
    Write-Host "后端已在运行：http://localhost:8080"
} else {
    Start-Process -FilePath "java" `
        -ArgumentList "-Xms256m", "-Xmx1024m", "-jar", $jar `
        -WorkingDirectory (Split-Path $jar) -WindowStyle Hidden
    if (-not (Wait-Http "http://localhost:8080/captchaImage" 90)) {
        throw "后端 90 秒内未就绪，查看 C:\home\ruoyi\logs 下的日志。"
    }
    Write-Host "后端已就绪：http://localhost:8080"
}

if ($WithFrontend) {
    if (Wait-Http "http://localhost/" 2) {
        Write-Host "前端已在运行：http://localhost"
    } else {
        $web = Join-Path $RuoYiRoot "RuoYi-Vue3"
        Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npm run dev" `
            -WorkingDirectory $web -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $env:TEMP "ruoyi-vite.out.log") `
            -RedirectStandardError (Join-Path $env:TEMP "ruoyi-vite.err.log")
        if (-not (Wait-Http "http://localhost/" 60)) {
            throw "前端 60 秒内未就绪，查看 $env:TEMP\ruoyi-vite.err.log。"
        }
        Write-Host "前端已就绪：http://localhost"
    }
}
