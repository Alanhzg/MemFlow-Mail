# MemFlow Mail 本地一键校验：提交前跑这个，等同于 CI 的 Windows 流程。
# 用法：powershell -ExecutionPolicy Bypass -File scripts/verify.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$failed = @()

Write-Host "==> 静态检查 (ruff)" -ForegroundColor Cyan
uv run ruff check app tests scripts
if ($LASTEXITCODE -ne 0) { $failed += "ruff" }

Write-Host "==> 后端测试 (pytest)" -ForegroundColor Cyan
uv run pytest -p no:cacheprovider
if ($LASTEXITCODE -ne 0) { $failed += "pytest" }

Write-Host "==> 前端类型检查 (tsc --noEmit)" -ForegroundColor Cyan
Push-Location frontend
npm.cmd run typecheck
if ($LASTEXITCODE -ne 0) { $failed += "typecheck" }

Write-Host "==> 前端生产构建 (vite build)" -ForegroundColor Cyan
npm.cmd run build
if ($LASTEXITCODE -ne 0) { $failed += "build" }
Pop-Location

Write-Host ""
if ($failed.Count -eq 0) {
    Write-Host "全部通过，可以提交。" -ForegroundColor Green
    exit 0
}

Write-Host ("校验失败：" + ($failed -join ", ")) -ForegroundColor Red
exit 1
