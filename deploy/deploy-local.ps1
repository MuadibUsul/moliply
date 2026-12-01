<#
.SYNOPSIS
  Build MOLIPLY Docker images locally on Windows (linux/amd64), stream them over SSH
  to the VPS, and release with zero compilation on the 4 GB RAM server.
.EXAMPLE
  .\deploy\deploy-local.ps1
  .\deploy\deploy-local.ps1 -ServerHost 192.255.140.230 -SkipTypecheck:$false
#>
param(
    [string]$ServerHost = "192.255.140.230",
    [string]$ServerUser = "deploy",
    [string]$SshKey = "$env:USERPROFILE\.ssh\veynod_deploy_ed25519",
    [string]$RemoteBase = "/home/deploy/moliply",
    [switch]$SkipWeb,
    [switch]$SkipApi
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path "$PSScriptRoot\..").Path
$Tag = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss")

Write-Host "==> [1/5] Checking local Docker daemon..." -ForegroundColor Cyan
docker info --format "{{.ServerVersion}}" | Out-Null

Write-Host "==> [2/5] Running local frontend TypeScript check (fast, zero VPS RAM)..." -ForegroundColor Cyan
Push-Location "$RepoRoot\recharge-gateway-frontend"
try {
    npx tsc --noEmit
} finally {
    Pop-Location
}

$Images = @()

if (-not $SkipApi) {
    Write-Host "==> [3/5] Building moliply-api:$Tag & moliply-worker:$Tag (linux/amd64)..." -ForegroundColor Cyan
    docker build --platform linux/amd64 `
        --build-arg INSTALL_PLAYWRIGHT=false `
        -t "moliply-api:$Tag" `
        "$RepoRoot\recharge-gateway-backend"
    $Images += "moliply-api:$Tag"

    docker build --platform linux/amd64 `
        --build-arg INSTALL_PLAYWRIGHT=true `
        -t "moliply-worker:$Tag" `
        "$RepoRoot\recharge-gateway-backend"
    $Images += "moliply-worker:$Tag"
}

if (-not $SkipWeb) {
    Write-Host "==> [3/5] Building moliply-web:$Tag (linux/amd64, SKIP_NEXT_TYPECHECK=1)..." -ForegroundColor Cyan
    docker build --platform linux/amd64 `
        --build-arg SKIP_NEXT_TYPECHECK=1 `
        -t "moliply-web:$Tag" `
        "$RepoRoot\recharge-gateway-frontend"
    $Images += "moliply-web:$Tag"
}

Write-Host "==> [4/5] Streaming compressed images to $ServerUser@$ServerHost ..." -ForegroundColor Cyan
$TarFile = Join-Path $env:TEMP "moliply-images-$Tag.tar.gz"
try {
    docker save @Images | gzip -1 > $TarFile
    $SizeMB = [math]::Round((Get-Item $TarFile).Length / 1MB, 1)
    Write-Host "    Archive size: $SizeMB MB -> uploading & loading..." -ForegroundColor DarkCyan
    Get-Content -Path $TarFile -Encoding Byte -ReadCount 0 | ssh -i $SshKey -o BatchMode=yes "$ServerUser@$ServerHost" "gunzip | docker load"
} finally {
    if (Test-Path $TarFile) { Remove-Item -Force $TarFile }
}

Write-Host "==> [5/5] Triggering zero-compile release on $ServerHost (tag: $Tag)..." -ForegroundColor Cyan
ssh -n -i $SshKey -o BatchMode=yes "$ServerUser@$ServerHost" `
    "MOLIPLY_BASE=$RemoteBase bash $RemoteBase/current/deploy/release-prebuilt.sh $Tag"

Write-Host "Deploy complete: $Tag" -ForegroundColor Green
