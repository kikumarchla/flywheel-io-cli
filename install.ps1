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
$DIST_DIR = "$DIR\dist"
$INST_DIR = "$DIR\inst"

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
        $FW_SITE_URL = $env:FW_SITE_URL -replace '/$', ''  # Remove trailing slash

        # Fetch CLI version
        try {
            $REMOTE_CLI_VERSION = Invoke-WebRequest -Uri "$FW_SITE_URL/xfer/version" -UseBasicParsing 2>$null `
                | Select-String -Pattern '"cli_version"\s*:\s*"([^"]*)"' | ForEach-Object { $_.Matches.Groups[1].Value }
        } catch {}

        if (-not $REMOTE_CLI_VERSION) {
            wrn "Failed to get CLI version from $FW_SITE_URL, falling back to $CLI_VERSION"
        } else {
            $CLI_VERSION = $REMOTE_CLI_VERSION
            log "Using CLI version $CLI_VERSION compatible with $FW_SITE_URL"

            $INSTALL_SCRIPT_URL = "$DIST/$CLI_VERSION/install.ps1"
            log "Fetching install script from $INSTALL_SCRIPT_URL"

            # Generate a random temp file name
            $TempFile = [System.IO.Path]::GetTempFileName()
            $INSTALL_SCRIPT_PATH = "$TempFile.ps1"  # Append .ps1 extension

            # Download the install script
            Invoke-WebRequest -Uri "$INSTALL_SCRIPT_URL" -OutFile $INSTALL_SCRIPT_PATH

            if (-not (Test-Path $INSTALL_SCRIPT_PATH -PathType Leaf)) {
                Write-Host "Error: Failed to fetch install script from $INSTALL_SCRIPT_URL" -ForegroundColor Red
                exit 1
            }

            # Execute the newly downloaded script
            log "Executing the downloaded script: $INSTALL_SCRIPT_PATH"
            & powershell -ExecutionPolicy Bypass -File $INSTALL_SCRIPT_PATH

            # Capture exit code and remove temp file
            $ExitCode = $LASTEXITCODE
            Remove-Item -Force $INSTALL_SCRIPT_PATH  # Clean up
            exit $ExitCode
        }
    }

    try {
        log "Installing Flywheel CLI $CLI_VERSION for Windows to $DIR..."

        if (Test-Path $INST_DIR) {
            log "Attempting to remove $INST_DIR"
            Remove-Item -Recurse -Force $INST_DIR | Out-Null
        }

        New-Item -Path $DIST_DIR -ItemType Directory -Force | Out-Null
        New-Item -Path $INST_DIR -ItemType Directory -Force | Out-Null
        Set-Location -Path $DIR
        download "fw-cli-$CLI_VERSION-windows-x86_64.tar.gz"
        $version = Get-Content -Path "$INST_DIR/PYTHON_VERSION"
        log "Found python version $version"
        download "python-$version-windows-x86_64.tar.gz"

create_bin
$paths=$env:Path -split ';'
$paths += "$DIR"
$sysPath=$paths -join ';'
[System.Environment]::SetEnvironmentVariable("Path", "$sysPath", "User")
        log "Installation complete"
    } catch {
        err "Installation Failed: $_"

        # Remove-Item -Recurse -Force $INST_DIR
    }
}

function download {
    param($arc)
    $arc_sha = "$arc.sha256"
    log "Downloading $arc_sha"
    Invoke-WebRequest -Uri "$DIST/$arc_sha" -OutFile "$DIST_DIR\$arc_sha"
    if (checksum $arc_sha) {
        log "Using cached $arc"
    } else {
        log "Downloading $arc"
        Invoke-WebRequest -Uri "$DIST/$arc" -OutFile "$DIST_DIR\$arc"
    }
    log "Extracting $arc to $INST_DIR"
    tar -xzf "$DIST_DIR\$arc" -C "$INST_DIR"
}

function create_bin {
    log "Creating executable in $DIR\$CMD"
    $bootstrapScriptPath = "$DIR\$CMD.bat"
    Set-Content -Path $bootstrapScriptPath -Value @'
@echo off
setlocal
set "DIR=%~dp0"
if exist "%DIR%inst" >nul 2>&1 (
    rmdir /s /q "%DIR%run" >nul 2>&1
    move "%DIR%inst" "%DIR%run" >nul 2>&1
)
set "FW_CLI_INSTALL_DIR=%DIR%"
"%FW_CLI_INSTALL_DIR%run\python.exe" -Im fw_cli.main %*
'@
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
    param([string]$messaage)
    err $message
    exit 1
}

function checksum {
    param($file)
    $checksum = ((Get-Content "$DIST_DIR\$file") -Split "  ")[0]
    $origFile = ((Get-Content "$DIST_DIR\$file") -Split "  ")[1]
    try {
        $calculatedChecksum = (Get-FileHash "$DIST_DIR\$origFile" -Algorithm SHA256).Hash.ToLower()
        if ($checksum -eq $calculatedChecksum) {
            return $true
        }
    } catch {}
    return $false
}

main $args
