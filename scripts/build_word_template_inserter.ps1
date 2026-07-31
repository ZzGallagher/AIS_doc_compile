param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$spec = Join-Path $projectRoot "tools\word_template_inserter\Word_Template_Inserter.spec"
$version = "V2.03"
$distributionPath = Join-Path $projectRoot "tools\word_template_inserter\dist_$version"
$artifactName = "Word_Template_Inserter_$version.exe"

if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
    throw "未找到 PyInstaller。请先在当前 Python 环境安装：python -m pip install pyinstaller"
}

$arguments = @(
    "--noconfirm",
    "--clean",
    "--distpath", $distributionPath,
    "--workpath", (Join-Path $projectRoot "build\word_template_inserter"),
    $spec
)
if ($Clean) {
    $arguments = @("--clean") + $arguments
}

Push-Location $projectRoot
try {
    & pyinstaller @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller 构建失败，退出码：$LASTEXITCODE"
    }
    Write-Host "已生成：$(Join-Path $distributionPath $artifactName)"
}
finally {
    Pop-Location
}
