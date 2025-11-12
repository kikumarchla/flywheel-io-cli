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
$VERSION_DIR = "$DIR\versions"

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
        New-Item -Path $VERSION_DIR -ItemType Directory -Force | Out-Null
        Set-Location -Path $DIR
        download "fw-cli-$CLI_VERSION-windows-x86_64.tar.gz"
        $version = Get-Content -Path "$INST_DIR/PYTHON_VERSION"
        log "Found python version $version"
        download "python-$version-windows-x86_64.tar.gz"

        $ACTUAL_VERSION = extract_version
        set_version $ACTUAL_VERSION
        create_bin

        Remove-Item -Recurse -Force $DIST_DIR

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

function extract_version {
    # extract actual version from fw_cli dist-info directory
    $DIST_INFO = Get-ChildItem -Path "$INST_DIR/Lib/site-packages/" -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like "fw_cli-*.dist-info" } |
        Select-Object -First 1
    if ($DIST_INFO) {
        if ($DIST_INFO.Name -match 'fw_cli-(.+)\.dist-info') {
            $ACTUAL_VERSION = $matches[1]
            log "Extracted version: $ACTUAL_VERSION"
            return $ACTUAL_VERSION
        } else {
            wrn "Could not parse version from dist-info directory name: $($DIST_INFO.Name)"
        }
    } else {
        wrn "Could not find fw_cli dist-info directory, using version: $CLI_VERSION"
    }
    return $CLI_VERSION
}

function set_version {
    param([string]$version)

    # extract minor version (e.g., "1.2.3" -> "1.2")
    if ($version -match '^(\d+\.\d+)') {
        $MINOR_VERSION = $matches[1]
    } else {
        wrn "Could not extract minor version from $version, using full version"
        $MINOR_VERSION = $version
    }

    $RUN_DIR = "$VERSION_DIR\$MINOR_VERSION"

    # move inst to version-specific directory
    if (Test-Path $RUN_DIR) {
        log "Removing existing version directory: $RUN_DIR"
        Remove-Item -Recurse -Force $RUN_DIR
    }

    log "Moving installation to $RUN_DIR"
    Move-Item -Path "$INST_DIR" -Destination "$RUN_DIR"

    # update directory junction to point to new version
    $ACTIVE_JUNCTION = "$DIR\active"
    if (Test-Path $ACTIVE_JUNCTION) {
        log "Removing existing active junction"
        # Remove junction (must use cmd /c rmdir for junctions)
        cmd /c "rmdir `"$ACTIVE_JUNCTION`"" 2>$null
    }

    log "Creating junction: active -> versions\$MINOR_VERSION"
    New-Item -ItemType Junction -Path $ACTIVE_JUNCTION -Target $RUN_DIR | Out-Null

    # keep only the 10 most recent minor versions
    if (Test-Path $VERSION_DIR) {
        $versions = Get-ChildItem -Path $VERSION_DIR -Directory |
            Sort-Object Name -Descending |
            Select-Object -Skip 10

        foreach ($old_version in $versions) {
            log "Removing old version: $($old_version.Name)"
            Remove-Item -Recurse -Force $old_version.FullName
        }
    }
}

function create_bin {
    log "Creating executable in $DIR\$CMD"
    $PYTHON_BIN = "$DIR\active\python.exe"
    # Test if Python binary can be executed
    $pythonTest = & $PYTHON_BIN -V 2>&1
    if ($LASTEXITCODE -ne 0) {
        die "Python binary cannot be executed: $PYTHON_BIN"
    }
    $bootstrapScriptPath = "$DIR\$CMD.bat"
    Set-Content -Path $bootstrapScriptPath -Value @'
@echo off
setlocal
set "DIR=%~dp0"
if exist "%DIR%run" >nul 2>&1 (
    rmdir /s /q "%DIR%run" >nul 2>&1
)
set "FW_CLI_INSTALL_DIR=%DIR%"
"%FW_CLI_INSTALL_DIR%active\python.exe" -Im fw_cli.main %*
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
