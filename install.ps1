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
                | Select-String -Pattern '"latest_cli_version"\s*:\s*"([^"]*)"' | ForEach-Object { $_.Matches.Groups[1].Value }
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

    # store the original CLI_VERSION for downloading
    $DOWNLOAD_VERSION = $CLI_VERSION
    # if CLI_VERSION is not semver format, fetch the full version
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

        New-Item -Path $VERSION_DIR -ItemType Directory -Force | Out-Null

        # check if version already exists
        if (Test-Path "$VERSION_DIR\$CLI_VERSION") {
            log "Version $CLI_VERSION already installed, setting as active"
            # update directory junction to point to existing version
            $ACTIVE_JUNCTION = "$DIR\active"
            if (Test-Path $ACTIVE_JUNCTION) {
                # Remove junction (must use cmd /c rmdir for junctions)
                cmd /c "rmdir `"$ACTIVE_JUNCTION`"" 2>$null
            }
            New-Item -ItemType Junction -Path $ACTIVE_JUNCTION -Target "$VERSION_DIR\$CLI_VERSION" | Out-Null
            create_bin
            update_path
            log "Installation complete"
            return
        }

        if (Test-Path $INST_DIR) {
            log "Attempting to remove $INST_DIR"
            Remove-Item -Recurse -Force $INST_DIR | Out-Null
        }

        New-Item -Path $DIST_DIR -ItemType Directory -Force | Out-Null
        New-Item -Path $INST_DIR -ItemType Directory -Force | Out-Null
        Set-Location -Path $DIR
        download "fw-cli-$DOWNLOAD_VERSION-windows-x86_64.tar.gz"
        $version = Get-Content -Path "$INST_DIR/PYTHON_VERSION"
        log "Found python version $version"
        download "python-$version-windows-x86_64.tar.gz"
        set_version
        create_bin
        update_path
        Remove-Item -Recurse -Force $DIST_DIR
        log "Installation complete"
    } catch {
        err "Installation Failed: $_"

        # Remove-Item -Recurse -Force $INST_DIR
    } finally {
        Pop-Location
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

function set_version {
    $RUN_DIR = "$VERSION_DIR\$CLI_VERSION"

    # move inst to version-specific directory (version doesn't exist yet)
    log "Moving installation to $RUN_DIR"
    Move-Item -Path "$INST_DIR" -Destination "$RUN_DIR"

    # update directory junction to point to new version
    $ACTIVE_JUNCTION = "$DIR\active"
    if (Test-Path $ACTIVE_JUNCTION) {
        log "Removing existing active junction"
        # Remove junction (must use cmd /c rmdir for junctions)
        cmd /c "rmdir `"$ACTIVE_JUNCTION`"" 2>$null
    }

    log "Creating junction: active -> versions\$CLI_VERSION"
    New-Item -ItemType Junction -Path $ACTIVE_JUNCTION -Target $RUN_DIR | Out-Null

    # cleanup old versions, keeping last patch version for each minor version
    # and excluding the currently running version and newly installed version
    if (Test-Path $VERSION_DIR) {
        Push-Location $VERSION_DIR

        $RUNNING_VERSION = $env:FW_CLI_RUNNING_VERSION

        # get all version directories
        $ALL_VERSIONS = Get-ChildItem -Directory |
            Where-Object { $_.Name -match '^\d+' } |
            Sort-Object { [Version]($_.Name -replace '-.*$', '') } -Descending |
            Select-Object -ExpandProperty Name

        # track minor versions and their latest patch
        $MINOR_MAP = @{}
        foreach ($version in $ALL_VERSIONS) {
            # extract minor version (e.g., "1.2.3" -> "1.2")
            if ($version -match '^(\d+\.\d+)') {
                $minor = $matches[1]
                # check if we've already seen this minor version
                if (-not $MINOR_MAP.ContainsKey($minor)) {
                    # first occurrence is the latest patch for this minor
                    $MINOR_MAP[$minor] = $version
                }
            }
        }

        # determine which versions to keep
        $KEEP_VERSIONS = $MINOR_MAP.Values

        # remove versions not in keep list and not currently running or newly installed
        foreach ($version in $ALL_VERSIONS) {
            # always keep the newly installed version
            if ($version -eq $CLI_VERSION) {
                continue
            }
            # check if it's in the keep list (latest patch for its minor)
            if ($KEEP_VERSIONS -contains $version) {
                continue
            }
            # check if it's the currently running version
            if ($RUNNING_VERSION -and $version -eq $RUNNING_VERSION) {
                log "Preserving running version: $version"
                continue
            }
            # remove old version
            log "Removing old version: $version"
            Remove-Item -Recurse -Force "$VERSION_DIR\$version"
        }

        Pop-Location
    }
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
if exist "%DIR%run" rmdir /s /q "%DIR%run" >nul 2>&1
for /f "delims=" %%i in ('powershell -nop -c "(Get-Item '%DIR%active').Target | Split-Path -Leaf" 2^>nul') do set "FW_CLI_RUNNING_VERSION=%%i"
set "FW_CLI_INSTALL_DIR=%DIR%"
"%FW_CLI_INSTALL_DIR%active\python.exe" -Im fw_cli.main %*
'@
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
    param([string]$messaage)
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
