# 清理 data/ 下的测试与演示残留。
#
# 默认只列出将要删除的内容（预览模式）；确认无误后加 -Apply 才会真正删除。
# 永远保留 memflow_mail.sqlite3、credential.key 以及 data 目录本身。
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File scripts/clean_data.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/clean_data.ps1 -Apply

param(
    [switch]$Apply
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dataDir = Join-Path $root "data"

# 这些是真实业务数据，任何情况下都不参与清理。
$protected = @("memflow_mail.sqlite3", "credential.key")

if (-not (Test-Path $dataDir)) {
    Write-Host "data 目录不存在，无需清理。" -ForegroundColor Yellow
    exit 0
}

# 1) pytest 运行残留目录
$targets = @(Get-ChildItem -Path $dataDir -Directory -Filter "pytest-*" -ErrorAction SilentlyContinue)
$targets += @(Get-ChildItem -Path $dataDir -Directory -Filter "pytest_*" -ErrorAction SilentlyContinue)
$targets += @(Get-ChildItem -Path $dataDir -Directory -Filter "review-*" -ErrorAction SilentlyContinue)

# 2) 演示数据库及其 -wal/-shm 附属文件、演示密钥
$demoFiles = @(Get-ChildItem -Path $dataDir -File -ErrorAction SilentlyContinue | Where-Object {
    ($_.Name -like "*demo*" -or $_.Name -like "*-smoke.sqlite3*" -or $_.Name -like "pytest-*") -and
    ($protected -notcontains $_.Name)
})

function Get-TotalSizeKB {
    param([object[]]$Items)
    $sum = 0
    foreach ($item in $Items) {
        if ($item.PSIsContainer) {
            $sum += (Get-ChildItem -Path $item.FullName -Recurse -File -ErrorAction SilentlyContinue |
                     Measure-Object -Property Length -Sum).Sum
        } else {
            $sum += $item.Length
        }
    }
    return [math]::Round($sum / 1KB, 1)
}

if ($targets.Count -eq 0 -and $demoFiles.Count -eq 0) {
    Write-Host "没有需要清理的测试或演示残留。" -ForegroundColor Green
    exit 0
}

$sizeKB = Get-TotalSizeKB -Items ($targets + $demoFiles)
$sizeMB = [math]::Round($sizeKB / 1024, 1)

Write-Host ""
Write-Host "将清理 $($targets.Count) 个目录、$($demoFiles.Count) 个文件，共约 $sizeMB MB" -ForegroundColor Cyan
Write-Host "保留：$($protected -join '、')" -ForegroundColor DarkGray
Write-Host ""

foreach ($dir in $targets) {
    Write-Host ("  [目录] " + $dir.Name)
}
foreach ($file in $demoFiles) {
    Write-Host ("  [文件] " + $file.Name)
}

if (-not $Apply) {
    Write-Host ""
    Write-Host "以上为预览。确认无误后执行：" -ForegroundColor Yellow
    Write-Host "  powershell -ExecutionPolicy Bypass -File scripts/clean_data.ps1 -Apply" -ForegroundColor Yellow
    exit 0
}

$removed = 0
$failed = @()

foreach ($dir in $targets) {
    try {
        Remove-Item -Path $dir.FullName -Recurse -Force -ErrorAction Stop
        $removed++
    } catch {
        $failed += $dir.Name
    }
}
foreach ($file in $demoFiles) {
    try {
        Remove-Item -Path $file.FullName -Force -ErrorAction Stop
        $removed++
    } catch {
        $failed += $file.Name
    }
}

Write-Host ""
Write-Host "已清理 $removed 项，释放约 $sizeMB MB。" -ForegroundColor Green

if ($failed.Count -gt 0) {
    Write-Host ""
    Write-Host "以下 $($failed.Count) 项未能删除：" -ForegroundColor Yellow
    foreach ($name in $failed) {
        Write-Host ("  " + $name)
    }
    Write-Host ""
    Write-Host "常见原因与处理方式：" -ForegroundColor DarkGray
    Write-Host "  1. 文件被占用：关闭正在运行的后端/浏览器后重试。" -ForegroundColor DarkGray
    Write-Host "  2. 目录 ACL 损坏（Get-Acl 也报拒绝访问）：需要用管理员权限" -ForegroundColor DarkGray
    Write-Host "     重新打开终端后重试，或直接在资源管理器中删除。" -ForegroundColor DarkGray
    Write-Host "  这些目录不影响应用运行，只是占用少量磁盘。" -ForegroundColor DarkGray
}
