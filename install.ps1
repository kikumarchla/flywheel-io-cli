$CLI_VERSION="latest"
$CMD = "fw-beta"
$USAGE = @"
Usage:
  irm https://storage.googleapis.com/flywheel-dist/fw-cli/stable/install.ps1 | iex

Download and install Flywheel CLI beta to `$FW_CLI_INSTALL_DIR [default: $HOME\.fw]
The '$CMD' command is added to the `$PATH via the current user's environment variables.
"@

$DIST = "https://storage.googleapis.com/flywheel-dist/fw-cli"
$DIR = $env:FW_CLI_INSTALL_DIR
if (-not $DIR) {
    $DIR = "$HOME\.fw"
}
$DIR = $DIR.TrimEnd('\', '/')
$DIST_DIR = "$DIR\dist"
$INST_DIR = "$DIR\inst"
$VERSION_DIR = "$DIR\versions"
$PYTHON_DIR = "$DIR\python"
$PYTHON_BIN = $env:FW_CLI_PYTHON_BIN
$ErrorActionPreference = "Stop"
$ProgressPreference = 'SilentlyContinue'

function main {
    param($args)

    if ($args -contains "help" -or $args -contains "-h" -or $args -contains "--help") {
        Write-Host $USAGE
        exit
    }

    $platform = "$([System.Environment]::OSVersion.Platform)"
    if ($platform -notmatch "Win32NT") {
        die "Unsupported platform: $platform"
    }

    $deps = @("Invoke-WebRequest", "tar")
    foreach ($dep in $deps) {
        if (-not (Get-Command $dep -ErrorAction SilentlyContinue)) {
            die "Missing required command: $dep"
        }
    }

    if ($env:FW_SITE_URL) {
        $FW_SITE_URL = $env:FW_SITE_URL -replace '/$', ''
        try {
            $REMOTE_CLI_VERSION = Invoke-WebRequest -Uri "$FW_SITE_URL/xfer/version" -UseBasicParsing 2>$null `
                | Select-String -Pattern '"latest_cli_version"\s*:\s*"([^"]*)"' | ForEach-Object { $_.Matches.Groups[1].Value }
        } catch {}
        if (-not $REMOTE_CLI_VERSION) {
            wrn "Failed to get CLI version from $FW_SITE_URL, falling back to $CLI_VERSION"
        } else {
            $CLI_VERSION = $REMOTE_CLI_VERSION
            log "Using CLI version $CLI_VERSION compatible with $FW_SITE_URL"
            $INSTALL_SCRIPT_URL = "$DIST/$CLI_VERSION/install.ps1"
            log "Fetching install script from $INSTALL_SCRIPT_URL"
            $TempFile = [System.IO.Path]::GetTempFileName()
            $INSTALL_SCRIPT_PATH = "$TempFile.ps1"
            Invoke-WebRequest -Uri "$INSTALL_SCRIPT_URL" -OutFile $INSTALL_SCRIPT_PATH
            if (-not (Test-Path $INSTALL_SCRIPT_PATH -PathType Leaf)) {
                Write-Host "Error: Failed to fetch install script from $INSTALL_SCRIPT_URL" -ForegroundColor Red
                exit 1
            }
            log "Executing the downloaded script: $INSTALL_SCRIPT_PATH"
            & powershell -ExecutionPolicy Bypass -File $INSTALL_SCRIPT_PATH
            $ExitCode = $LASTEXITCODE
            Remove-Item -Force $INSTALL_SCRIPT_PATH
            exit $ExitCode
        }
    }
    $DOWNLOAD_VERSION = $CLI_VERSION
    if (-not (is_semver $CLI_VERSION)) {
        $VERSION_URL = "$DIST/$CLI_VERSION/VERSION"
        log "Fetching full version from $VERSION_URL"
        try {
            $FULL_VERSION = (Invoke-RestMethod -Uri $VERSION_URL).Trim()
            if ($FULL_VERSION) {
                log "Resolved $CLI_VERSION to version $FULL_VERSION"
                $CLI_VERSION = $FULL_VERSION
            } else {
                wrn "Failed to fetch version from $VERSION_URL, using $CLI_VERSION"
            }
        } catch {
            wrn "Failed to fetch version from $VERSION_URL, using $CLI_VERSION"
        }
    }

    Push-Location
    try {
        log "Installing Flywheel CLI $CLI_VERSION for Windows to $DIR..."
        if (Test-Path $INST_DIR) {
            Remove-Item -Recurse -Force $INST_DIR | Out-Null
        }
        New-Item -Path $VERSION_DIR -ItemType Directory -Force | Out-Null
        New-Item -Path $PYTHON_DIR -ItemType Directory -Force | Out-Null
        Set-Location -Path $DIR
        if (Test-Path "$VERSION_DIR\$CLI_VERSION") {
            $EXISTING_PYTHON_REF = ""
            if (Test-Path "$VERSION_DIR\$CLI_VERSION\PYTHON_REF") {
                $EXISTING_PYTHON_REF = Get-Content "$VERSION_DIR\$CLI_VERSION\PYTHON_REF" -Raw
                $EXISTING_PYTHON_REF = $EXISTING_PYTHON_REF.Trim()
            }
            if ($PYTHON_BIN) {
                $PYTHON_REF = "system:$PYTHON_BIN"
            } else {
                if ($EXISTING_PYTHON_REF -match '^system:') {
                    $PYTHON_REF = ""
                } else {
                    $PYTHON_REF = $EXISTING_PYTHON_REF
                }
            }
            if ($PYTHON_REF -and $EXISTING_PYTHON_REF -eq $PYTHON_REF) {
                log "Version $CLI_VERSION already installed, setting as active"
                $ACTIVE_JUNCTION = "$DIR\active"
                if (Test-Path $ACTIVE_JUNCTION) {
                    cmd /c "rmdir `"$ACTIVE_JUNCTION`"" 2>$null
                }
                New-Item -ItemType Junction -Path $ACTIVE_JUNCTION -Target "$VERSION_DIR\$CLI_VERSION" | Out-Null
                create_bin
                update_path
                log "Installation complete"
                return
            }
            log "Python source changed, reinstalling $CLI_VERSION"
            Remove-Item -Recurse -Force "$VERSION_DIR\$CLI_VERSION"
        }
        New-Item -Path $DIST_DIR -ItemType Directory -Force | Out-Null
        New-Item -Path $INST_DIR -ItemType Directory -Force | Out-Null
        download "fw-cli-$DOWNLOAD_VERSION-windows-x86_64.tar.gz"
        $PYTHON_VERSION = (Get-Content -Path "$INST_DIR\PYTHON_VERSION").Trim()
        if ($PYTHON_BIN) {
            log "Using system Python: $PYTHON_BIN"
            $PYTHON_EXEC = $PYTHON_BIN
            $PYTHON_SOURCE = "system"
            $PYTHON_REF = "system:$PYTHON_BIN"
        } else {
            $PYTHON_INSTALL_DIR = "$PYTHON_DIR\$PYTHON_VERSION-windows-x86_64"
            if (Test-Path $PYTHON_INSTALL_DIR) {
                log "Using cached Python $PYTHON_VERSION (windows-x86_64)"
            } else {
                log "Downloading Python $PYTHON_VERSION (windows-x86_64)"
                New-Item -Path $PYTHON_INSTALL_DIR -ItemType Directory -Force | Out-Null
                download "python-$PYTHON_VERSION-windows-x86_64.tar.gz" $PYTHON_INSTALL_DIR
            }
            $PYTHON_EXEC = "$PYTHON_INSTALL_DIR\python.exe"
            $PYTHON_SOURCE = "bundled"
            $PYTHON_REF = "$PYTHON_VERSION-windows-x86_64"
        }
        install_cli_version
        create_bin
        update_path
        Remove-Item -Recurse -Force $DIST_DIR
        log "Installation complete"
    } catch {
        err "Installation Failed: $_"
    } finally {
        Pop-Location
    }
}

function download {
    param($arc, $dest = $INST_DIR)
    $arc_sha = "$arc.sha256"
    log "Downloading $arc_sha"
    Invoke-WebRequest -Uri "$DIST/$arc_sha" -OutFile "$DIST_DIR\$arc_sha"
    if (checksum $arc_sha) {
        log "Using cached $arc"
    } else {
        log "Downloading $arc"
        Invoke-WebRequest -Uri "$DIST/$arc" -OutFile "$DIST_DIR\$arc"
    }
    log "Extracting $arc to $dest"
    tar -xzf "$DIST_DIR\$arc" -C "$dest"
}

function install_cli_version {
    $RUN_DIR = "$VERSION_DIR\$CLI_VERSION"
    New-Item -Path $RUN_DIR -ItemType Directory -Force | Out-Null
    log "Creating virtual environment for CLI $CLI_VERSION"
    & $PYTHON_EXEC -m venv --without-pip "$RUN_DIR\venv"
    Set-Content -Path "$RUN_DIR\PYTHON_REF" -Value $PYTHON_REF -NoNewline
    $PYTHON_MINOR = $PYTHON_VERSION -replace '^(\d+\.\d+).*', '$1'
    $CLI_SITE_PACKAGES = "$INST_DIR\Lib\site-packages"
    $VENV_SITE_PACKAGES = "$RUN_DIR\venv\Lib\site-packages"
    if (-not (Test-Path $CLI_SITE_PACKAGES)) {
        die "Expected site-packages not found in $CLI_SITE_PACKAGES"
    }
    log "Installing CLI and dependencies to virtual environment"
    Copy-Item -Path "$CLI_SITE_PACKAGES\*" -Destination $VENV_SITE_PACKAGES -Recurse -Force
    Remove-Item -Recurse -Force $INST_DIR
    $ACTIVE_JUNCTION = "$DIR\active"
    if (Test-Path $ACTIVE_JUNCTION) {
        cmd /c "rmdir `"$ACTIVE_JUNCTION`"" 2>$null
    }
    New-Item -ItemType Junction -Path $ACTIVE_JUNCTION -Target $RUN_DIR | Out-Null
    cleanup_old_versions
}

function cleanup_old_versions {
    if (-not (Test-Path $VERSION_DIR)) { return }
    Push-Location $VERSION_DIR
    $RUNNING_VERSION = $env:FW_CLI_RUNNING_VERSION
    $ALL_VERSIONS = Get-ChildItem -Directory |
        Where-Object { $_.Name -match '^\d+' } |
        Sort-Object { [Version]($_.Name -replace '-.*$', '') } -Descending |
        Select-Object -ExpandProperty Name
    $MINOR_MAP = @{}
    foreach ($version in $ALL_VERSIONS) {
        if ($version -match '^(\d+\.\d+)\.') {
            $minor = $matches[1]
            if (-not $MINOR_MAP.ContainsKey($minor)) {
                $MINOR_MAP[$minor] = $version
            } else {
                $existing = $MINOR_MAP[$minor]
                if ($version -notmatch '-' -and $existing -match '-') {
                    $MINOR_MAP[$minor] = $version
                }
            }
        }
    }
    $KEEP_VERSIONS = $MINOR_MAP.Values
    foreach ($version in $ALL_VERSIONS) {
        if ($version -eq $CLI_VERSION) { continue }
        if ($KEEP_VERSIONS -contains $version) { continue }
        if ($RUNNING_VERSION -and $version -eq $RUNNING_VERSION) {
            log "Preserving running version: $version"
            continue
        }
        log "Removing old version: $version"
        Remove-Item -Recurse -Force "$VERSION_DIR\$version"
    }
    Pop-Location
    cleanup_python_cache
}

function cleanup_python_cache {
    if (-not (Test-Path $PYTHON_DIR)) { return }
    Push-Location $PYTHON_DIR
    $REFERENCED_PYTHONS = @()
    if (Test-Path $VERSION_DIR) {
        Get-ChildItem -Path $VERSION_DIR -Directory | ForEach-Object {
            $python_ref_file = Join-Path $_.FullName "PYTHON_REF"
            if (Test-Path $python_ref_file) {
                $python_ref = (Get-Content $python_ref_file -Raw).Trim()
                if ($python_ref -notmatch '^system:') {
                    $REFERENCED_PYTHONS += $python_ref
                }
            }
        }
    }
    Get-ChildItem -Directory | Where-Object { $_.Name -match '-' } | ForEach-Object {
        if ($_.Name -notin $REFERENCED_PYTHONS) {
            log "Removing unreferenced Python interpreter: $($_.Name)"
            Remove-Item -Recurse -Force $_.FullName
        }
    }
    Pop-Location
}

function update_path {
    $paths=$env:Path -split ';'
    if ($paths -notcontains $DIR) {
        $paths += "$DIR"
        $sysPath=$paths -join ';'
        [System.Environment]::SetEnvironmentVariable("Path", "$sysPath", "User")
        log "Start a new shell to use '$CMD'"
    }
}

function create_bin {
    log "Creating executable in $DIR\$CMD"
    $PYTHON_PATH = if ($PYTHON_BIN) { $PYTHON_BIN } else { "$DIR\active\venv\Scripts\python.exe" }
    $pythonTest = & $PYTHON_PATH -V 2>&1
    if ($LASTEXITCODE -ne 0) {
        die "Python binary cannot be executed: $PYTHON_PATH"
    }
    $bootstrapScriptPath = "$DIR\$CMD.bat"
    Set-Content -Path $bootstrapScriptPath -Value @"
@echo off
setlocal
set "DIR=%~dp0"
if exist "%DIR%run" rmdir /s /q "%DIR%run" >nul 2>&1
for /f "delims=" %%i in ('powershell -nop -c "(Get-Item '%DIR%active').Target | Split-Path -Leaf" 2^>nul') do set "FW_CLI_RUNNING_VERSION=%%i"
set "FW_CLI_PYTHON_BIN=$env:FW_CLI_PYTHON_BIN"
set "FW_CLI_INSTALL_DIR=%DIR%"
"$PYTHON_PATH" -Im fw_cli.main %*
set EXIT_CODE=%ERRORLEVEL%
set "UPDATE_TRIGGER=%DIR%update-pending.bat"
if exist "%UPDATE_TRIGGER%" (
    move /y "%UPDATE_TRIGGER%" "%UPDATE_TRIGGER%.running" >nul 2>&1
    call "%UPDATE_TRIGGER%.running" %*
    set UPDATE_EXIT=!ERRORLEVEL!
    del /f /q "%UPDATE_TRIGGER%.running" >nul 2>&1
    exit /b !UPDATE_EXIT!
)
exit /b %EXIT_CODE%
"@
}

function is_semver {
    param([string]$version)
    return $version -match '^\d+\.\d+\.\d+'
}

function log {
    param([string]$message)
    Write-Host "INFO: $message"
}

function wrn {
    param([string]$message)
    Write-Host "WARNING: $message" -ForegroundColor DarkYellow
}

function err {
    param([string]$message)
    Write-Host "ERROR: $message" -ForegroundColor Red
}

function die {
    param([string]$message)
    err $message
    exit 1
}

function checksum {
    param($file)
    $checksum = ((Get-Content "$DIST_DIR\$file") -Split "  ")[0]
    $origFile = ((Get-Content "$DIST_DIR\$file") -Split "  ")[1]
    try {
        $calculatedChecksum = (Get-FileHash "$DIST_DIR\$origFile" -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash.ToLower()
        if ($checksum -eq $calculatedChecksum) {
            return $true
        }
    } catch {}
    return $false
}

main $args
