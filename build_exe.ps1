[CmdletBinding()]
param(
    [switch]$Sign,
    [switch]$CreateLocalDevCert,
    [switch]$RequireTrustedSignature,
    [string]$TimestampUrl
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$projectRoot = $PSScriptRoot
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$issText = Get-Content -LiteralPath (Join-Path $projectRoot "installer.iss") -Raw -Encoding UTF8
$appVersion = [regex]::Match($issText, '#define AppVersion "([^"]+)"').Groups[1].Value
if (-not $appVersion) { throw "未能从 installer.iss 读取 AppVersion。" }

$signScript = Join-Path $projectRoot "sign_windows.ps1"
$signShellPath = Join-Path $PSHOME "pwsh.exe"
if (-not (Test-Path -LiteralPath $signShellPath)) {
    $pwshCommand = Get-Command pwsh.exe -ErrorAction SilentlyContinue
    if ($pwshCommand) {
        $signShellPath = $pwshCommand.Source
    }
    else {
        $signShellPath = "powershell.exe"
    }
}
$installerPath = Join-Path $projectRoot "installer-output\WallpaperMotionStudio-Setup-$appVersion.exe"
$signRequested = $Sign.IsPresent -or
    $CreateLocalDevCert.IsPresent -or
    $env:WMS_SIGN -eq "1" -or
    $env:WMS_CREATE_LOCAL_DEV_CERT -eq "1" -or
    -not [string]::IsNullOrWhiteSpace($env:WMS_CODE_SIGN_THUMBPRINT) -or
    -not [string]::IsNullOrWhiteSpace($env:WMS_CODE_SIGN_PFX)
$createLocalDevCert = $CreateLocalDevCert.IsPresent -or $env:WMS_CREATE_LOCAL_DEV_CERT -eq "1"

if (-not (Test-Path -LiteralPath $python)) {
    Write-Host "创建项目虚拟环境..."
    python -m venv .venv
}

Write-Host "安装/检查运行与打包依赖..."
& $python -m pip install --upgrade pip
& $python -m pip install -r (Join-Path $projectRoot "requirements.txt")
& $python -m pip install -r (Join-Path $projectRoot "requirements-build.txt")

$ffmpeg = Join-Path $projectRoot "bin\ffmpeg.exe"
$ffprobe = Join-Path $projectRoot "bin\ffprobe.exe"
if (-not (Test-Path -LiteralPath $ffmpeg) -or -not (Test-Path -LiteralPath $ffprobe)) {
    $systemFfmpegCmd = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
    $systemFfprobeCmd = Get-Command ffprobe.exe -ErrorAction SilentlyContinue
    $systemFfmpeg = if ($systemFfmpegCmd) { $systemFfmpegCmd.Source } else { $null }
    $systemFfprobe = if ($systemFfprobeCmd) { $systemFfprobeCmd.Source } else { $null }
    if ($systemFfmpeg) { Copy-Item -LiteralPath $systemFfmpeg -Destination $ffmpeg -Force }
    if ($systemFfprobe) { Copy-Item -LiteralPath $systemFfprobe -Destination $ffprobe -Force }
}
if (-not (Test-Path -LiteralPath $ffmpeg) -or -not (Test-Path -LiteralPath $ffprobe)) {
    throw "缺少 bin\ffmpeg.exe 或 bin\ffprobe.exe，请先放入内置 FFmpeg/FFprobe。"
}

Write-Host "语法检查..."
$compilePaths = @(
    (Join-Path $projectRoot "wallpaper_studio"),
    (Join-Path $projectRoot "main.py"),
    (Join-Path $projectRoot "tools")
)
if (Test-Path -LiteralPath (Join-Path $projectRoot "tests")) {
    $compilePaths += (Join-Path $projectRoot "tests")
}
& $python -m compileall -q @compilePaths
if ($LASTEXITCODE -ne 0) { throw "Python 语法检查失败。" }

$distDir = Join-Path $projectRoot "dist\WallpaperMotionStudio"
if (Test-Path -LiteralPath $distDir) {
    Write-Host "清理旧 onedir 输出，避免已删除效果的历史资产残留：$distDir"
    Remove-Item -LiteralPath $distDir -Recurse -Force
}

Write-Host "开始 PyInstaller onedir 打包..."
& $python -m PyInstaller --noconfirm --clean (Join-Path $projectRoot "WallpaperMotionStudio.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败。" }

$distDir = Join-Path $projectRoot "dist\WallpaperMotionStudio"
$exe = Join-Path $distDir "WallpaperMotionStudio.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "未找到打包产物：$exe" }

# 开始菜单“使用说明”快捷方式和便携版根目录需要直接看到这些文档。
foreach ($docName in @("使用说明.txt", "README.md", "RELEASE_NOTES.md", "THIRD_PARTY_NOTICES.md", "LICENSE")) {
    $docPath = Join-Path $projectRoot $docName
    if (Test-Path -LiteralPath $docPath) {
        Copy-Item -LiteralPath $docPath -Destination $distDir -Force
    }
}

# README 使用相对路径引用展示图；复制到便携版根目录，保证解压后图片仍可显示。
$readmeAssetDir = Join-Path $projectRoot "assets\readme"
$distReadmeAssetDir = Join-Path $distDir "assets\readme"
if (Test-Path -LiteralPath $readmeAssetDir) {
    New-Item -ItemType Directory -Path $distReadmeAssetDir -Force | Out-Null
    Get-ChildItem -LiteralPath $readmeAssetDir -File | Copy-Item -Destination $distReadmeAssetDir -Force
}
$readmeIconPath = Join-Path $projectRoot "assets\app-icon.png"
if (Test-Path -LiteralPath $readmeIconPath) {
    New-Item -ItemType Directory -Path (Join-Path $distDir "assets") -Force | Out-Null
    Copy-Item -LiteralPath $readmeIconPath -Destination (Join-Path $distDir "assets\app-icon.png") -Force
}

if ($signRequested) {
    Write-Host "签名主程序：$exe"
    $signArgs = @{
        Path = $exe
        AutoSelect = $true
    }
    if ($createLocalDevCert) { $signArgs.CreateLocalDevCert = $true }
    if ($RequireTrustedSignature.IsPresent) { $signArgs.RequireTrusted = $true }
    if (-not [string]::IsNullOrWhiteSpace($TimestampUrl)) { $signArgs.TimestampUrl = $TimestampUrl }

    & $signScript @signArgs
    if ($LASTEXITCODE -ne 0) { throw "主程序签名失败。" }
} else {
    Write-Host "未配置代码签名证书，主程序保持未签名。"
}

Write-Host "目录版打包完成：$exe"

$iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
$isccPath = if ($iscc) { $iscc.Source } else {
    @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if ($isccPath) {
    Write-Host "检测到 Inno Setup：$isccPath"
    $isccArgs = @()

    if ($signRequested) {
        # Inno Setup 会把 $f 替换为带引号的待签文件路径；$q 是 Inno 的引号转义。
        $isccArgs += "/DSignedInstaller"
        $isccArgs += ('/Swms=$q{0}$q -NoProfile -ExecutionPolicy Bypass -File $q{1}$q -Path $f -AutoSelect' -f $signShellPath, $signScript)
    }
    else {
        $isccArgs += "/DUnsignedInstaller"
    }

    $isccArgs += (Join-Path $projectRoot "installer.iss")
    & $isccPath @isccArgs
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup 安装包生成失败。" }
} else {
    Write-Warning "未检测到 Inno Setup；已生成便携目录。安装 Inno Setup 后可执行：iscc installer.iss"
}

if ($signRequested -and (Test-Path -LiteralPath $installerPath)) {
    Write-Host "核对并签名安装包：$installerPath"
    $installerSignArgs = @{
        Path = $installerPath
        AutoSelect = $true
    }
    if ($createLocalDevCert) { $installerSignArgs.CreateLocalDevCert = $true }
    if ($RequireTrustedSignature.IsPresent) { $installerSignArgs.RequireTrusted = $true }
    if (-not [string]::IsNullOrWhiteSpace($TimestampUrl)) { $installerSignArgs.TimestampUrl = $TimestampUrl }

    & $signScript @installerSignArgs
    if ($LASTEXITCODE -ne 0) { throw "安装包签名失败。" }
}

$zipPath = Join-Path $projectRoot "WallpaperMotionStudio-v$appVersion-portable-win64.zip"
$sevenZipCmd = Get-Command 7z.exe -ErrorAction SilentlyContinue
$sevenZip = if ($sevenZipCmd) { $sevenZipCmd.Source } else { $null }
if (-not $sevenZip) {
    $sevenZip = @(
        "C:\Program Files\7-Zip\7z.exe",
        "C:\Program Files (x86)\7-Zip\7z.exe"
    ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}

if ($sevenZip) {
    Write-Host "生成便携版 ZIP：$zipPath"
    if (Test-Path -LiteralPath $zipPath) {
        Remove-Item -LiteralPath $zipPath -Force
    }
    $distParent = [System.IO.Path]::GetDirectoryName($distDir)
    Push-Location -LiteralPath $distParent
    try {
        & $sevenZip a -tzip -mx=5 -mmt=on -mcu=on $zipPath "WallpaperMotionStudio"
        if ($LASTEXITCODE -ne 0) { throw "便携版 ZIP 打包失败。" }
        & $sevenZip t $zipPath | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "便携版 ZIP 完整性测试失败。" }
    } finally {
        Pop-Location
    }
} else {
    Write-Warning "未检测到 7-Zip；已跳过便携 ZIP 自动生成，可手动压缩整个 dist\WallpaperMotionStudio 文件夹。"
}

$hashItems = @()
if (Test-Path -LiteralPath $installerPath) {
    $hashItems += Get-Item -LiteralPath $installerPath
}
if (Test-Path -LiteralPath $zipPath) {
    $hashItems += Get-Item -LiteralPath $zipPath
}
if ($hashItems.Count -gt 0) {
    $hashLines = foreach ($item in $hashItems) {
        $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $item.FullName).Hash.ToLowerInvariant()
        $sizeMb = [math]::Round($item.Length / 1MB, 1)
        $relativeName = [System.IO.Path]::GetRelativePath($projectRoot, $item.FullName).Replace('\', '/')
        "$hash  $relativeName  ($sizeMb MB)"
    }
    $sumPath = Join-Path $projectRoot "SHA256SUMS.txt"
    Set-Content -LiteralPath $sumPath -Value $hashLines -Encoding utf8
    Write-Host "已生成校验文件：$sumPath"
}

Write-Host "全部构建步骤完成。"
