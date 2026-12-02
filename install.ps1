#Requires -Version 5.1
<#
.SYNOPSIS
    threads-cli installer for Windows (PowerShell).

.DESCRIPTION
    Downloads the release wheel from GitHub and installs it with uv, pipx,
    or pip (auto-detected). Falls back to a git source install if the wheel
    download fails.

.EXAMPLE
    irm "https://raw.githubusercontent.com/quangdang46/threads_cli/main/install.ps1" | iex

.EXAMPLE
    .\install.ps1 -Version v0.1.0 -Method pipx -EasyMode -Verify
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

# === Config — all tunables in one place ===
$Package    = "threads-cli"          # dist name
$BinName    = "threads"              # console script on PATH
$Owner      = "quangdang46"
$Repo       = "threads_cli"
$Method     = ""                     # auto-detect: uv | pipx | pip
$PythonBin  = ""                     # auto-detect: python | py -3
$Version    = ""
$Easy       = $false                 # add bin dir to user PATH
$Verify     = $false
$FromSource = $false
$Uninstall  = $false
$Quiet      = $false
$DryRun     = $false
$Check      = $false
$MaxRetries = 3
$DownloadTimeoutSec = 120
$TmpDir     = $null
$LockDir    = Join-Path $env:TEMP "$Package-install.lock.d"

# === Logging ===
function Write-Info    { if (-not $Quiet) { Write-Host "[$Package] $args" } }
function Write-WarnMsg { Write-Host "[$Package] WARN: $($args -join ' ')" -ForegroundColor Yellow }
function Write-Ok      { if (-not $Quiet) { Write-Host "✓ $($args -join ' ')" -ForegroundColor Green } }
function Die           { Write-Host "ERROR: $($args -join ' ')" -ForegroundColor Red; exit 1 }

function Invoke-Logged {
    if ($DryRun) { Write-Info "DRY-RUN: $($args -join ' ')"; return }
    & $args[0] ($args | Select-Object -Skip 1)
    if ($LASTEXITCODE -ne 0) { Die "command failed: $($args -join ' ')" }
}

# === Args — supports both `--flag value` and `--flag=value` ===
$argv = @($args)
for ($i = 0; $i -lt $argv.Count; $i++) {
    $a = [string]$argv[$i]
    $inline = $null
    if ($a -match '^--([^=]+)=(.*)$') { $a = "--$($Matches[1])"; $inline = $Matches[2] }
    $takeValue = {
        if ($null -ne $inline) { return $inline }
        $i++; if ($i -ge $argv.Count) { Die "missing value for $a" }
        return [string]$argv[$i]
    }
    switch ($a) {
        "--method"       { $Method = & $takeValue; break }
        "--version"      { $Version = & $takeValue; break }
        "--python"       { $PythonBin = & $takeValue; break }
        "--easy-mode"    { $Easy = $true; break }
        "--verify"       { $Verify = $true; break }
        "--from-source"  { $FromSource = $true; break }
        "--uninstall"    { $Uninstall = $true; break }
        "--dry-run"      { $DryRun = $true; break }
        "--check"        { $Check = $true; break }
        "--quiet"        { $Quiet = $true; break }
        "-q"             { $Quiet = $true; break }
        "-h"             { $Check = $true; break }
        "--help" {
            @"
Usage: install.ps1 [options]

Options:
  --method uv|pipx|pip   Install tool (auto-detected if omitted)
  --version TAG          GitHub release tag, e.g. v0.1.0 (default: latest)
  --python PATH          Python interpreter for pip installs
  --easy-mode            Add install dir to user PATH
  --verify               Run 'threads version' after installing
  --from-source          Install from git tag instead of release wheel
  --uninstall            Remove threads-cli
  --dry-run              Print actions without making changes
  --check                Report install method, location, and version
  --quiet, -q            Suppress info output
"@ | Write-Host
            exit 0
        }
        default { Die "Unknown option: $a (try --help)" }
    }
}

# === Tool detection ===
function Get-PythonBin {
    if ($PythonBin) { return $PythonBin }
    foreach ($cand in @("python", "py")) {
        if (Get-Command $cand -ErrorAction SilentlyContinue) {
            if ($cand -eq "py") { return "py -3" }
            return $cand
        }
    }
    return "python"
}

function Get-Method {
    if ($Method) { return $Method }
    if (Get-Command uv -ErrorAction SilentlyContinue)     { return "uv" }
    if (Get-Command pipx -ErrorAction SilentlyContinue)   { return "pipx" }
    return "pip"
}

# === Uninstall ===
function Invoke-Uninstall {
    Write-Info "Uninstalling $Package..."
    if (-not $DryRun) {
        foreach ($cmd in @(
            @("uv", "tool", "uninstall", $Package),
            @("pipx", "uninstall", $Package)
        )) {
            $exe = Get-Command $cmd[0] -ErrorAction SilentlyContinue
            if ($exe) { & $cmd[0] ($cmd | Select-Object -Skip 1) 2>$null | Out-Null }
        }
        $py = Get-PythonBin
        & $py -m pip uninstall -y $Package 2>$null | Out-Null
    } else {
        Write-Info "DRY-RUN: uv tool uninstall / pipx uninstall / pip uninstall $Package"
    }
    Write-Ok "Uninstalled $Package"
    exit 0
}

# === Check mode ===
function Invoke-Check {
    Write-Host "Package : $Package ($Owner/$Repo)"
    Write-Host "Method  : $(if ($Method) { $Method } else { 'auto' })"
    foreach ($t in @("uv", "pipx", "python", "py")) {
        $c = Get-Command $t -ErrorAction SilentlyContinue
        if ($c) { Write-Host "  found: $t -> $($c.Source)" }
    }
    $py = Get-PythonBin
    & $py --version 2>&1 | ForEach-Object { Write-Host "  $_" }
    $bin = Get-Command $BinName -ErrorAction SilentlyContinue
    if ($bin) {
        Write-Host "  $BinName -> $($bin.Source)"
        & $BinName version 2>$null | ForEach-Object { Write-Host "  installed version: $_" }
    } else {
        Write-Host "  $BinName not on PATH"
    }
    exit 0
}

# === Version resolution ===
function Resolve-Version {
    if ($Version) { return }
    try {
        $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$Owner/$Repo/releases/latest" `
              -Headers @{ "Accept" = "application/vnd.github.v3+json" } `
              -TimeoutSec 30 -ErrorAction Stop
        $Version = $rel.tag_name
    } catch {
        try {
            $resp = Invoke-WebRequest -Uri "https://github.com/$Owner/$Repo/releases/latest" `
                    -MaximumRedirection 0 -ErrorAction SilentlyContinue -TimeoutSec 30
            $Version = ($resp.Headers.Location -split '/tag/')[-1]
        } catch { }
    }
    if (-not $Version -or $Version -notmatch '^v[0-9]') { Die "Could not resolve version (no GitHub releases yet?)" }
    Write-Info "Latest release: $Version"
}

# === Download with retry + resume ===
function Get-File {
    param([string]$Url, [string]$Dest)
    $partial = "$Dest.part"
    for ($attempt = 1; $attempt -le $MaxRetries; $attempt++) {
        try {
            $headers = @{}
            if ((Test-Path $partial) -and (Get-Item $partial).Length -gt 0) {
                $headers["Range"] = "bytes=$((Get-Item $partial).Length)-"
            }
            Invoke-WebRequest -Uri $Url -OutFile $partial -Headers $headers `
                -TimeoutSec $DownloadTimeoutSec -UseBasicParsing -ErrorAction Stop
            Move-Item -Force $partial $Dest
            return $true
        } catch {
            if ($attempt -lt $MaxRetries) {
                Write-WarnMsg "Download failed, retrying in 3s..."
                Start-Sleep -Seconds 3
            }
        }
    }
    return $false
}

function Test-Checksum {
    param([string]$Archive, [string]$SidecarUrl)
    $sidecar = Join-Path $TmpDir "checksum.sha256"
    if (-not (Get-File $SidecarUrl $sidecar)) { return }   # no sidecar -> skip
    $expected = (Get-Content $sidecar -Raw).Trim().Split()[0]
    $actual = (Get-FileHash -Algorithm SHA256 $Archive).Hash.ToLower()
    if ($expected.ToLower() -ne $actual) { Die "Checksum mismatch for $Archive" }
    Write-Info "Checksum verified"
}

# === Install ===
function Install-Wheel {
    param([string]$Wheel)
    switch ($Method) {
        "uv"   { Invoke-Logged @("uv", "tool", "install", "--force", $Wheel) }
        "pipx" { Invoke-Logged @("pipx", "install", "--force", $Wheel) }
        "pip" {
            $py = Get-PythonBin
            if ($DryRun) { Write-Info "DRY-RUN: $py -m pip install --user `"$Wheel`""; return }
            $pyArgs = $py -split ' '
            $exe = $pyArgs[0]; $rest = @($pyArgs | Select-Object -Skip 1)
            & $exe @rest -m pip install --user $Wheel
            if ($LASTEXITCODE -ne 0) {
                & $exe @rest -m pip install --user --break-system-packages $Wheel
                if ($LASTEXITCODE -ne 0) { Die "pip install failed" }
            }
        }
        default { Die "Unknown method: $Method" }
    }
}

function Install-FromSource {
    $spec = "git+https://github.com/$Owner/$Repo@$Version"
    Write-Info "Installing from source: $spec"
    switch ($Method) {
        "uv"   { Invoke-Logged @("uv", "tool", "install", "--force", $spec) }
        "pipx" { Invoke-Logged @("pipx", "install", "--force", $spec) }
        "pip" {
            $py = Get-PythonBin
            if ($DryRun) { Write-Info "DRY-RUN: $py -m pip install --user '$spec'"; return }
            $pyArgs = $py -split ' '
            $exe = $pyArgs[0]; $rest = @($pyArgs | Select-Object -Skip 1)
            & $exe @rest -m pip install --user $spec
            if ($LASTEXITCODE -ne 0) {
                & $exe @rest -m pip install --user --break-system-packages $spec
                if ($LASTEXITCODE -ne 0) { Die "pip install failed" }
            }
        }
    }
}

# === PATH helpers ===
function Get-BinDir {
    $bin = Get-Command $BinName -ErrorAction SilentlyContinue
    if ($bin) { return Split-Path $bin.Source -Parent }
    $py = Get-PythonBin
    try {
        $site = & $py -c "import site; print(site.getusersitepackages())" 2>$null
        # scripts live next to site-packages' parent 'Scripts' or 'bin'
        if ($site) {
            $scripts = Join-Path (Split-Path $site -Parent) "Scripts"
            if (Test-Path (Split-Path $site -Parent)) { return $scripts }
        }
    } catch { }
    return (Join-Path $env:USERPROFILE ".local\bin")
}

function Add-ToUserPath {
    param([string]$Dir)
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $parts = @($userPath -split ';' | Where-Object { $_ })
    if ($parts -contains $Dir) { Write-Info "$BinName is on user PATH via $Dir"; return }
    if ($DryRun) { Write-Info "DRY-RUN: append $Dir to user PATH"; return }
    $newPath = (@($parts) + $Dir) -join ';'
    [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
    Write-WarnMsg "PATH updated for future sessions — open a new terminal, or run: `$env:Path = `"$Dir;`$env:Path`""
}

function Test-Resolution {
    $bin = Get-Command $BinName -ErrorAction SilentlyContinue
    if (-not $bin) { return }
    $expectedVer = $Version -replace '^v', ''
    $actualVer = (& $BinName version 2>$null | Select-Object -First 1)
    if ($actualVer -and $actualVer.Trim() -ne $expectedVer) {
        Write-WarnMsg "===================================================="
        Write-WarnMsg "  '$BinName' resolves to an OLDER version!"
        Write-WarnMsg "  PATH resolves to : $($bin.Source) ($actualVer)"
        Write-WarnMsg "  just installed    : $expectedVer"
        Write-WarnMsg "  Fix: remove the old install or reorder PATH."
        Write-WarnMsg "===================================================="
    }
}

# === Cleanup / lock ===
function Remove-Lock {
    if ($TmpDir -and (Test-Path $TmpDir)) { Remove-Item -Recurse -Force $TmpDir -ErrorAction SilentlyContinue }
    if (Test-Path $LockDir) { Remove-Item -Recurse -Force $LockDir -ErrorAction SilentlyContinue }
}

# === Main ===
try {
    if ($Uninstall)  { Invoke-Uninstall }
    if ($Check)      { Invoke-Check }

    if (Test-Path $LockDir) { Die "Another install is running. If stuck, delete: $LockDir" }
    New-Item -ItemType Directory -Path $LockDir -Force | Out-Null
    $TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("threads-cli-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $TmpDir -Force | Out-Null

    $Method = Get-Method
    Write-Info "Install method: $Method"

    Resolve-Version
    $wheelVersion = $Version -replace '^v', ''
    $wheel = "threads_cli-$wheelVersion-py3-none-any.whl"
    $baseUrl = "https://github.com/$Owner/$Repo/releases/download/$Version"

    if (-not $FromSource) {
        $archive = Join-Path $TmpDir $wheel
        $wheelUrl = "$baseUrl/$wheel"
        if (Get-File $wheelUrl $archive) {
            Test-Checksum $archive "$wheelUrl.sha256"
            Install-Wheel $archive
        } else {
            Write-WarnMsg "Wheel download failed — falling back to source install..."
            Install-FromSource
        }
    } else {
        Install-FromSource
    }

    if ($Easy) { Add-ToUserPath (Get-BinDir) }
    elseif (-not $Quiet) {
        $dir = Get-BinDir
        $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
        if (($userPath -split ';') -notcontains $dir) {
            Write-WarnMsg "Add to PATH: [Environment]::SetEnvironmentVariable(`"Path`", `"$dir;`$([Environment]::GetEnvironmentVariable('Path','User'))`", `"User`")"
        }
    }

    if ($Verify) { & $BinName version 2>$null | ForEach-Object { Write-Host $_ } }
    Test-Resolution

    Write-Host ""
    Write-Ok "$Package installed ($Version)"
    Write-Host ""
    Write-Host "  Usage:"
    Write-Host "    $BinName --help"
    Write-Host "    $BinName version"
}
finally {
    Remove-Lock
}
