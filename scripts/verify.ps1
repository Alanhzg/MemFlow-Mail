# MemFlow Mail 本地一键校验：提交前跑这个，等同于 CI 的 Windows 流程。
#
# 默认执行：ruff 静态检查 -> pytest -> 前端类型检查 -> 生产构建
# 加 -Full 额外运行浏览器测试（需要本机安装 Chrome 或 Edge，耗时更长）
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File scripts/verify.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/verify.ps1 -Full

param(
    [switch]$Full
)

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

if ($Full) {
    Write-Host "==> 浏览器冒烟 (test:ui)" -ForegroundColor Cyan
    npm.cmd run test:ui
    if ($LASTEXITCODE -ne 0) { $failed += "test:ui" }

    Write-Host "==> 浏览器端到端 (test:e2e)" -ForegroundColor Cyan
    npm.cmd run test:e2e
    if ($LASTEXITCODE -ne 0) { $failed += "test:e2e" }
}
Pop-Location

Write-Host ""
if ($failed.Count -eq 0) {
    if ($Full) {
        Write-Host "全部通过（含浏览器测试），可以提交。" -ForegroundColor Green
    } else {
        Write-Host "全部通过，可以提交。" -ForegroundColor Green
        Write-Host "未运行浏览器测试；需要时加 -Full 参数。" -ForegroundColor DarkGray
    }
    exit 0
}

Write-Host ("校验失败：" + ($failed -join ", ")) -ForegroundColor Red
exit 1
