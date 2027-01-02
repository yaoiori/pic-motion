# Wallpaper Motion Studio - Windows Authenticode signing helper
# 本机开发证书只能验证“文件已被某证书签名”，不能让公网用户信任。
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string[]]$Path,

    [string]$Thumbprint = $env:WMS_CODE_SIGN_THUMBPRINT,
    [string]$PfxPath = $env:WMS_CODE_SIGN_PFX,
    [string]$PfxPassword = $env:WMS_CODE_SIGN_PFX_PASSWORD,
    [string]$TimestampUrl = $(if ($env:WMS_CODE_SIGN_TIMESTAMP_URL) { $env:WMS_CODE_SIGN_TIMESTAMP_URL } else { "http://timestamp.digicert.com" }),

    [switch]$AutoSelect,
    [switch]$CreateLocalDevCert,
    [switch]$RequireTrusted,
    [switch]$VerifyOnly,

    [string]$LocalCertSubject = "CN=Wallpaper Motion Studio Local Dev, O=yaoiori, E=77308456@qq.com"
)

$ErrorActionPreference = "Stop"

function Get-LocalDevelopmentPfx {
    $pfxPath = Join-Path $PSScriptRoot "certs\wms-local-dev.pfx"
    if (-not (Test-Path -LiteralPath $pfxPath)) { return $null }

    $passwordPath = Join-Path $PSScriptRoot "certs\wms-local-dev.pfx.password"
    $password = if (Test-Path -LiteralPath $passwordPath) {
        (Get-Content -LiteralPath $passwordPath -Raw -Encoding UTF8).Trim()
    } else {
        ""
    }

    return [pscustomobject]@{
        Path = $pfxPath
        Password = $password
    }
}

function Find-SignTool {
    $candidates = New-Object System.Collections.Generic.List[string]
    $kitRoots = @(${env:ProgramFiles(x86)}, $env:ProgramFiles) | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Select-Object -Unique

    foreach ($kitRoot in $kitRoots) {
        $binRoot = Join-Path $kitRoot "Windows Kits\10\bin"
        if (-not (Test-Path -LiteralPath $binRoot)) { continue }

        Get-ChildItem -LiteralPath $binRoot -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -as [version] } |
            ForEach-Object {
                $x64Tool = Join-Path $_.FullName "x64\signtool.exe"
                $x86Tool = Join-Path $_.FullName "x86\signtool.exe"
                if (Test-Path -LiteralPath $x64Tool) { $candidates.Add($x64Tool) }
                elseif (Test-Path -LiteralPath $x86Tool) { $candidates.Add($x86Tool) }
            }
    }

    $found = $candidates |
        Sort-Object -Unique |
        Sort-Object @{
            Expression = {
                $x64Dir = Split-Path $_ -Parent
                $versionDir = Split-Path $x64Dir -Parent
                [version](Split-Path $versionDir -Leaf)
            }
            Descending = $true
        } |
        Select-Object -First 1

    if ($found) { return $found }

    $command = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }

    throw "未找到 signtool.exe。请安装 Windows SDK，或把 signtool.exe 加入 PATH。"
}

function Test-CodeSigningCertificate {
    param([System.Security.Cryptography.X509Certificates.X509Certificate2]$Certificate)

    if (-not $Certificate) { return $false }

    $eku = $Certificate.Extensions |
        Where-Object { $_.Oid.Value -eq "2.5.29.37" } |
        Select-Object -First 1

    if (-not $eku) { return $false }

    if ($eku -is [System.Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension]) {
        return @($eku.EnhancedKeyUsages | Where-Object { $_.Value -eq "1.3.6.1.5.5.7.3.3" }).Count -gt 0
    }

    return $eku.Format($false).Contains("1.3.6.1.5.5.7.3.3")
}

function Get-CodeSigningCertificates {
    $certs = @()

    foreach ($storePath in @("Cert:\CurrentUser\My", "Cert:\LocalMachine\My")) {
        $certs += Get-ChildItem -LiteralPath $storePath -ErrorAction SilentlyContinue |
            Where-Object { Test-CodeSigningCertificate -Certificate $_ }
    }

    return $certs
}

function Get-CertFromStore {
    param([Parameter(Mandatory = $true)][string]$CertificateThumbprint)

    $cert = Get-CodeSigningCertificates |
        Where-Object { $_.Thumbprint -eq $CertificateThumbprint -and $_.HasPrivateKey } |
        Select-Object -First 1

    if ($cert) { return $cert }

    throw "证书库中找不到带私钥的代码签名证书：$CertificateThumbprint"
}

function Get-BestCodeSigningCert {
    return Get-CodeSigningCertificates |
        Where-Object { $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date) } |
        Sort-Object NotAfter -Descending |
        Select-Object -First 1
}

function Import-PfxCertificate {
    param(
        [Parameter(Mandatory = $true)][string]$CertificatePath,
        [string]$Password
    )

    if (-not (Test-Path -LiteralPath $CertificatePath)) {
        throw "找不到 PFX 证书：$CertificatePath"
    }

    $resolvedPath = (Resolve-Path -LiteralPath $CertificatePath).Path
    $flags = [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::Exportable

    # 只在当前进程内读取 PFX；SignTool 也直接使用 PFX，避免 32/64 位或不同宿主下证书库不可见。
    # 使用字符串密码重载，避免某些精简宿主无法自动加载 Microsoft.PowerShell.Security。
    return [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
        $resolvedPath,
        [string]$Password,
        $flags
    )
}

function New-LocalDevelopmentCert {
    $existing = Get-CodeSigningCertificates |
        Where-Object { $_.Subject -eq $LocalCertSubject -and $_.NotAfter -gt (Get-Date) } |
        Sort-Object NotAfter -Descending |
        Select-Object -First 1

    if ($existing) { return $existing }

    # 部分 Windows 环境的 New-SelfSignedCertificate 会遇到默认 CSP 提供程序缺失，
    # 这里用 .NET/Cng 创建后经 PFX 持久化到 CurrentUser\My。
    $rsa = [System.Security.Cryptography.RSA]::Create(3072)
    $tempPfx = $null

    try {
        $distinguishedName = [System.Security.Cryptography.X509Certificates.X500DistinguishedName]::new($LocalCertSubject)
        $request = [System.Security.Cryptography.X509Certificates.CertificateRequest]::new(
            $distinguishedName,
            $rsa,
            [System.Security.Cryptography.HashAlgorithmName]::SHA256,
            [System.Security.Cryptography.RSASignaturePadding]::Pkcs1
        )

        $ekuOids = [System.Security.Cryptography.OidCollection]::new()
        [void]$ekuOids.Add([System.Security.Cryptography.Oid]::new("1.3.6.1.5.5.7.3.3", "Code Signing"))
        $request.CertificateExtensions.Add(
            [System.Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension]::new($ekuOids, $false)
        )
        $request.CertificateExtensions.Add(
            [System.Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new($false, $false, 0, $false)
        )

        $notBefore = (Get-Date).AddDays(-1)
        $notAfter = (Get-Date).AddYears(3)
        $createdCertificate = $request.CreateSelfSigned($notBefore, $notAfter)

        $pfxPassword = [guid]::NewGuid().ToString("N")
        $tempPfx = Join-Path ([System.IO.Path]::GetTempPath()) ("wms-dev-cert-{0}.pfx" -f [guid]::NewGuid().ToString("N"))
        [System.IO.File]::WriteAllBytes(
            $tempPfx,
            $createdCertificate.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Pfx, $pfxPassword)
        )

        $keyFlags = [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::PersistKeySet -bor
                    [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::Exportable
        $persistedCertificate = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
            $tempPfx,
            [string]$pfxPassword,
            $keyFlags
        )

        $store = [System.Security.Cryptography.X509Certificates.X509Store]::new(
            [System.Security.Cryptography.X509Certificates.StoreName]::My,
            [System.Security.Cryptography.X509Certificates.StoreLocation]::CurrentUser
        )
        $store.Open([System.Security.Cryptography.X509Certificates.OpenFlags]::ReadWrite)
        try {
            $existingInStore = $store.Certificates.Find(
                [System.Security.Cryptography.X509Certificates.X509FindType]::FindByThumbprint,
                $persistedCertificate.Thumbprint,
                $false
            )

            if ($existingInStore.Count -eq 0) {
                $store.Add($persistedCertificate)
            } else {
                $persistedCertificate = $existingInStore[0]
            }
        }
        finally {
            $store.Close()
        }

        $certsDirectory = Join-Path $PSScriptRoot "certs"
        if (-not (Test-Path -LiteralPath $certsDirectory)) {
            New-Item -ItemType Directory -Path $certsDirectory -Force | Out-Null
        }

        $localPfxPath = Join-Path $certsDirectory "wms-local-dev.pfx"
        $localPasswordPath = Join-Path $certsDirectory "wms-local-dev.pfx.password"
        $localPassword = [guid]::NewGuid().ToString("N")
        $localPfxBytes = $persistedCertificate.Export(
            [System.Security.Cryptography.X509Certificates.X509ContentType]::Pfx,
            $localPassword
        )
        [System.IO.File]::WriteAllBytes($localPfxPath, $localPfxBytes)
        [System.IO.File]::WriteAllText($localPasswordPath, $localPassword, [System.Text.UTF8Encoding]::new($false))

        return $persistedCertificate
    }
    finally {
        if ($tempPfx -and (Test-Path -LiteralPath $tempPfx)) {
            Remove-Item -LiteralPath $tempPfx -Force
        }
        $rsa.Dispose()
    }
}

function Invoke-SignTool {
    param(
        [Parameter(Mandatory = $true)][string]$ToolPath,
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][System.Security.Cryptography.X509Certificates.X509Certificate2]$Certificate,
        [string]$TimestampServer,
        [string]$PfxPath,
        [string]$PfxPassword
    )

    $signArgs = @(
        "sign",
        "/fd", "SHA256",
        "/td", "SHA256"
    )

    if (-not [string]::IsNullOrWhiteSpace($PfxPath)) {
        $signArgs += @("/f", $PfxPath)
        if (-not [string]::IsNullOrEmpty($PfxPassword)) {
            $signArgs += @("/p", $PfxPassword)
        }
    }
    else {
        $signArgs += @("/sha1", $Certificate.Thumbprint)
    }

    if (-not [string]::IsNullOrWhiteSpace($TimestampServer)) {
        $signArgs += @("/tr", $TimestampServer)
    }

    $signArgs += @("/v", $FilePath)

    & $ToolPath @signArgs | Out-Host
    return $LASTEXITCODE
}

$signtool = Find-SignTool
$certificate = $null

if (-not $VerifyOnly) {
    if (-not [string]::IsNullOrWhiteSpace($Thumbprint)) {
        $certificate = Get-CertFromStore -CertificateThumbprint $Thumbprint
    }
    elseif (-not [string]::IsNullOrWhiteSpace($PfxPath)) {
        $certificate = Import-PfxCertificate -CertificatePath $PfxPath -Password $PfxPassword
    }
    elseif ($AutoSelect) {
        $certificate = Get-BestCodeSigningCert

        if (-not $certificate) {
            $localPfx = Get-LocalDevelopmentPfx
            if ($localPfx) {
                $PfxPath = $localPfx.Path
                $PfxPassword = $localPfx.Password
                $certificate = Import-PfxCertificate -CertificatePath $PfxPath -Password $PfxPassword
            }
        }

        if (-not $certificate -and $CreateLocalDevCert) {
            $certificate = New-LocalDevelopmentCert
            $localPfx = Get-LocalDevelopmentPfx
            if ($localPfx) {
                $PfxPath = $localPfx.Path
                $PfxPassword = $localPfx.Password
            }
        }

        if (-not $certificate) {
            throw "未找到可用代码签名证书。请配置 WMS_CODE_SIGN_THUMBPRINT / WMS_CODE_SIGN_PFX，或允许创建本机开发证书。"
        }
    }
    elseif ($CreateLocalDevCert) {
        $certificate = New-LocalDevelopmentCert
    }
    else {
        throw "未指定代码签名证书。请使用 -AutoSelect、-CreateLocalDevCert，或配置证书环境变量。"
    }
}

$failed = 0
$results = @()

foreach ($rawPath in $Path) {
    if (-not (Test-Path -LiteralPath $rawPath -PathType Leaf)) {
        throw "文件不存在：$rawPath"
    }

    $filePath = (Resolve-Path -LiteralPath $rawPath).Path
    $signature = Get-AuthenticodeSignature -LiteralPath $filePath

    if ($VerifyOnly) {
        $results += [pscustomobject]@{
            File = $filePath
            Status = $signature.Status.ToString()
            Signer = if ($signature.SignerCertificate) { $signature.SignerCertificate.Subject } else { $null }
            Thumbprint = if ($signature.SignerCertificate) { $signature.SignerCertificate.Thumbprint } else { $null }
            TimeStamper = if ($signature.TimeStamperCertificate) { $signature.TimeStamperCertificate.Subject } else { $null }
        }

        if ($RequireTrusted -and $signature.Status -ne "Valid") { $failed++ }
        continue
    }

    if ($signature.SignerCertificate -and
        $signature.SignerCertificate.Thumbprint -eq $certificate.Thumbprint -and
        $signature.Status -ne "HashMismatch") {
        Write-Host "已使用同一证书签名，跳过：$filePath"
    }
    else {
        $timestampServers = @()
        if (-not [string]::IsNullOrWhiteSpace($TimestampUrl)) {
            $timestampServers = $TimestampUrl -split ";" | ForEach-Object { $_.Trim() } | Where-Object { $_ }
        }
        else {
            $timestampServers = @(
                "http://timestamp.digicert.com",
                "http://timestamp.sectigo.com",
                "http://timestamp.globalsign.com/tsa/r6advanced1"
            )
        }

        $signatureWritten = $false
        foreach ($timestampServer in $timestampServers) {
            $exitCode = Invoke-SignTool -ToolPath $signtool -FilePath $filePath -Certificate $certificate -TimestampServer $timestampServer -PfxPath $PfxPath -PfxPassword $PfxPassword
            $postSignature = Get-AuthenticodeSignature -LiteralPath $filePath

            if ($postSignature.SignerCertificate -and
                $postSignature.SignerCertificate.Thumbprint -eq $certificate.Thumbprint -and
                $postSignature.Status -ne "HashMismatch") {
                $signatureWritten = $true
                if ($exitCode -ne 0 -or -not $postSignature.TimeStamperCertificate) {
                    Write-Warning "签名已写入，但时间戳服务未成功完成：$timestampServer"
                }
                break
            }
        }

        if (-not $signatureWritten) {
            Write-Warning "所有时间戳服务均未完成，改为不带时间戳签名；生产发布应排查网络或时间戳服务。"
            $exitCode = Invoke-SignTool -ToolPath $signtool -FilePath $filePath -Certificate $certificate -TimestampServer $null -PfxPath $PfxPath -PfxPassword $PfxPassword
            $postSignature = Get-AuthenticodeSignature -LiteralPath $filePath

            if ($exitCode -ne 0 -or -not $postSignature.SignerCertificate -or $postSignature.Status -eq "HashMismatch") {
                throw "SignTool 签名失败：$filePath"
            }
        }
    }

    $signature = Get-AuthenticodeSignature -LiteralPath $filePath

    if (-not $signature.SignerCertificate) {
        throw "签名后仍未找到签名者：$filePath"
    }
    if ($signature.Status -eq "HashMismatch") {
        throw "签名哈希不匹配：$filePath"
    }

    if ($signature.Status -eq "Valid") {
        Write-Host "签名有效：$filePath"
    }
    else {
        Write-Warning "签名已嵌入，但当前信任状态为 $($signature.Status)：$filePath"
        Write-Warning "自签名或新证书不会自动获得公网 SmartScreen 信誉；对外分发仍需公开信任证书或 SignPath 等方案。"
    }

    if ($RequireTrusted -and $signature.Status -ne "Valid") {
        $failed++
    }

    $results += [pscustomobject]@{
        File = $filePath
        Status = $signature.Status.ToString()
        Signer = $signature.SignerCertificate.Subject
        Thumbprint = $signature.SignerCertificate.Thumbprint
        TimeStamper = if ($signature.TimeStamperCertificate) { $signature.TimeStamperCertificate.Subject } else { $null }
    }
}

$results | Format-Table -AutoSize

if ($failed -gt 0) {
    exit 1
}

exit 0
