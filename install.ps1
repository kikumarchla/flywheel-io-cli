# PowerShell equivalent of install.sh

$CLI_VERSION="latest"
$CMD = "fw-beta"
$USAGE = @"
Usage:
  Invoke-WebRequest https://storage.googleapis.com/flywheel-dist/fw-cli/$CLI_VERSION/fw-cli-$CLI_VERSION-windows.zip | Expand-Archive -DestinationPath [path]

Download and install Flywheel CLI beta to `$FW_CLI_INSTALL_DIR [default: $HOME\.fw]
The '$CMD' command is added to the `$PATH via the current user's environment variables.
"@

$DIST = "https://storage.googleapis.com/flywheel-dist/fw-cli"
$DIR = "$HOME\.fw"
$DIST_DIR = "$DIR\dist"
$INST_DIR = "$DIR\inst"

function download {
    param($file)
    $arc = "$DIST/$file"
    $arc_sha = "$arc.sha256"

    # Download the file and checksum
    log "Downloading $arc"
    Invoke-WebRequest -Uri $arc -OutFile "$DIST_DIR\$file"

    log "Verifying checksum..."
    checksum $file

    log "Extracting $DIST_DIR\$file to $INST_DIR"
    Expand-Archive -Path "$DIST_DIR\$file" -DestinationPath "$INST_DIR"
}

function create_bin {
    log "Creating executable in $DIR\$CMD"
    $scriptPath = "$DIR\$CMD.ps1"
    Set-Content -Path $scriptPath -Value @'
$DIR = Split-Path $PSCommandPath
if (Test-Path "$DIR\inst") {
    Remove-Item -Recurse -Force "$DIR\run" -ErrorAction 'silentlyContinue'
    Move-Item "$DIR\inst" "$DIR\run"
}
$env:FW_CLI_INSTALL_DIR = $DIR
& "$env:FW_CLI_INSTALL_DIR\run\python.exe" -Im fw_cli.main -- $args

'@

    Set-ItemProperty $scriptPath -Name IsReadOnly -Value $false
    Set-ItemProperty $scriptPath -Name Attributes -Value "Hidden"
}

function log {
    param([string]$message)
    Write-Host "INFO: $message"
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
    $checksumTool = Get-Command shasum -ErrorAction SilentlyContinue
    if (-not $checksumTool) {
        $checksumTool = Get-Command certutil -ErrorAction SilentlyContinue
        if ($checksumTool) {
            & certutil -hashfile "$DIST_DIR\$file" SHA256
        } else {
            die "No checksum tool available"
        }
    } else {
        & shasum -a 256 "$DIST_DIR\$file"
    }
}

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

    $deps = @("curl", "Expand-Archive")
    foreach ($dep in $deps) {
        if (-not (Get-Command $dep -ErrorAction SilentlyContinue)) {
            die "Missing required command: $dep"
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
        download "fw-cli-$CLI_VERSION-windows-x86_64.zip"
        $version = Get-Content -Path "$INST_DIR/PYTHON_VERSION"
        log "Found python version $version"
        download "python-$version-windows-x86_64.zip"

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

# Call the main function
main $args
