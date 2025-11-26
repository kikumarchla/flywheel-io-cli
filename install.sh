#!/bin/sh
set -aeu
test -z "${TRACE:-}" || set -x

CLI_VERSION=${FW_CLI_VERSION:-latest}
PYTHON_BIN=${FW_CLI_PYTHON_BIN:-}
DIR=${FW_CLI_INSTALL_DIR:-"$HOME/.fw"}
DIST_DIR=$DIR/dist
INST_DIR=$DIR/inst
VERSION_DIR=$DIR/versions
DIST=https://storage.googleapis.com/flywheel-dist/fw-cli
CMD=fw-beta
COLUMNS=80
USAGE="Usage:
  curl $DIST/$CLI_VERSION/install.sh | sh

Download and install Flywheel CLI beta to \$FW_CLI_INSTALL_DIR [default: ~/.fw]
The '$CMD' command is added to the \$PATH via the current user's shell profile.
"

main() {
    echo "$*" | grep -Eqvx "help|-h|--help" || { echo "$USAGE"; exit; }
    PLATFORM=$(uname -sm | tr "[:upper:]" "[:lower:]" | tr " " "-")
    echo "$PLATFORM" | grep -Eqx "linux-(x86_64|aarch64)|darwin-(x86_64|arm64)" \
        || die "Unsupported platform: $PLATFORM"
    MUSL=$(echo "$PLATFORM" | grep -vq linux || ldd /bin/ls | grep -o musl || :)
    if [ -n "$MUSL" ] && [ -z "$PYTHON_BIN" ]; then
        has python3 || die "Missing required dependency: python3 (musl libc)"
        PYTHON_BIN=$(which python3)
    fi
    HTTP_BIN=$(has wget && echo "wget" || echo "curl")
    SHASUM_BIN=$(has shasum && echo "shasum" || echo sha256sum)
    for DEP in grep sed tar "$HTTP_BIN" "$SHASUM_BIN"; do
        has "$DEP" || die "Missing required dependency: $DEP"
    done
    if [ -n "${FW_SITE_URL:-}" ]; then
        FETCH_CMD=${HTTP_BIN}_fetch
        FW_SITE_URL=${FW_SITE_URL%/}
        VERSION_EXP='s/.*"latest_cli_version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p'
        FETCHED_DATA=$($FETCH_CMD "$FW_SITE_URL/xfer/version" 2>/dev/null)
        REMOTE_CLI_VERSION=$(echo "$FETCHED_DATA" | sed -n "$VERSION_EXP")
        if [ -z "$REMOTE_CLI_VERSION" ]; then
            wrn "Failed to get CLI version from $FW_SITE_URL, fallback to $CLI_VERSION"
        else
            CLI_VERSION=$REMOTE_CLI_VERSION
            log "Using CLI version $CLI_VERSION compatible with $FW_SITE_URL"
            INSTALL_SCRIPT_URL="$DIST/$CLI_VERSION/install.sh"
            log "Fetching install script from $INSTALL_SCRIPT_URL"
            INSTALL_SCRIPT=$($FETCH_CMD "$INSTALL_SCRIPT_URL" 2>/dev/null)
            if [ -z "$INSTALL_SCRIPT" ]; then
                die "Failed to fetch install script from $INSTALL_SCRIPT_URL"
            fi
            exec sh -c "$($FETCH_CMD "$INSTALL_SCRIPT_URL")"
        fi
    fi

    # store the original CLI_VERSION for downloading
    DOWNLOAD_VERSION=$CLI_VERSION
    # if CLI_VERSION is not semver format, fetch the full version
    if ! is_semver "$CLI_VERSION"; then
        FETCH_CMD=${HTTP_BIN}_fetch
        VERSION_URL="$DIST/$CLI_VERSION/VERSION"
        log "Fetching full version from $VERSION_URL"
        FULL_VERSION=$($FETCH_CMD "$VERSION_URL" 2>/dev/null | tr -d '[:space:]')
        if [ -n "$FULL_VERSION" ]; then
            log "Resolved $CLI_VERSION to version $FULL_VERSION"
            CLI_VERSION=$FULL_VERSION
        else
            wrn "Failed to fetch version from $VERSION_URL, using $CLI_VERSION"
        fi
    fi

    log "Installing Flywheel CLI $CLI_VERSION ($PLATFORM) to $DIR..."
    trap cleanup HUP INT EXIT TERM
    rm -rf "$INST_DIR"
    mkdir -p "$DIST_DIR" "$INST_DIR"
    cd "$DIR" || die "Cannot cd into $DIR"
    if [ -n "$PYTHON_BIN" ]; then
        download "fw-cli-$DOWNLOAD_VERSION-wheel.tar.gz"
        test -d "$DIR/venv" || "$PYTHON_BIN" -m venv "$DIR/venv"
        echo "fw-cli @ file://$(printf '%s\n' "$INST_DIR"/fw_cli*.whl)" \
          >> "$INST_DIR/requirements.txt"
        PYTHON_BIN=$DIR/venv/bin/python
        "$PYTHON_BIN" -m pip install -qU pip setuptools wheel
        "$PYTHON_BIN" -m pip install -qr"$INST_DIR/requirements.txt"
        rm -rf "$INST_DIR"
    else
        mkdir -p "$VERSION_DIR"
        # check if version already exists
        if [ -d "$VERSION_DIR/$CLI_VERSION" ]; then
            log "Version $CLI_VERSION already installed, setting as active"
            rm -f "$DIR/active"
            ln -s "versions/$CLI_VERSION" "$DIR/active"
            create_bin
            test "${FW_CLI_UPDATE_PROFILE:-true}" != true || update_profile
            exit 0
        fi
        download "fw-cli-$DOWNLOAD_VERSION-$PLATFORM.tar.gz"
        PYTHON_VERSION=$(cat "$INST_DIR/PYTHON_VERSION")
        download "python-$PYTHON_VERSION-$PLATFORM.tar.gz"
        set_version
    fi
    create_bin
    test "${FW_CLI_UPDATE_PROFILE:-true}" != true || update_profile
    rm -rf "$DIST_DIR"
}

download() {(
    cd "$DIST_DIR" || die "Cannot cd into $DIST_DIR"
    ARCHIVE=$1
    CHECKSUM=$1.sha256
    if [ -s "$CHECKSUM" ] && [ -n "${CI_COMMIT_SHA:-}" ]; then
        log "Using cached $CHECKSUM"
    else
        log "Downloading $CHECKSUM"
        rm -f "$CHECKSUM"
        "${HTTP_BIN}_dl" "$DIST/$CHECKSUM"
    fi
    if checksum "$CHECKSUM"; then
        log "Using cached $ARCHIVE"
    else
        log "Downloading $ARCHIVE"
        rm -f "$ARCHIVE"
        "${HTTP_BIN}_dl" "$DIST/$ARCHIVE"
    fi
    log "Verifying $CHECKSUM"
    checksum "$CHECKSUM"
    log "Extracting $ARCHIVE"
    tar xzf "$DIST_DIR/$ARCHIVE" -C "$INST_DIR"
)}

set_version() {
    RUN_DIR=$VERSION_DIR/$CLI_VERSION
    # move inst to version-specific directory (version doesn't exist yet)
    mv "$INST_DIR" "$RUN_DIR"
    # update symbolic link to point to new version
    rm -f "$DIR/active"
    ln -s "versions/$CLI_VERSION" "$DIR/active"
    # cleanup old versions, keeping last patch version for each minor version
    # and excluding the currently running version and newly installed version
    if [ -d "$VERSION_DIR" ]; then
        cd "$VERSION_DIR" || return
        RUNNING_VERSION=${FW_CLI_RUNNING_VERSION:-}
        # get all version directories
        ALL_VERSIONS=$(find . -maxdepth 1 -type d -name "[0-9]*" | sed 's|^\./||' | sort -rV)
        # track minor versions and their latest patch
        MINOR_MAP=""
        for version in $ALL_VERSIONS; do
            # extract minor version (e.g., "1.2.3" -> "1.2")
            minor=$(echo "$version" | sed 's/\([0-9][0-9]*\.[0-9][0-9]*\).*/\1/')
            # check if we've already seen this minor version
            if ! echo "$MINOR_MAP" | grep -q "^$minor:"; then
                # first occurrence is the latest patch for this minor
                MINOR_MAP="$MINOR_MAP$minor:$version"
            fi
        done
        # determine which versions to keep
        KEEP_VERSIONS=$(echo "$MINOR_MAP" | sed 's/^[^:]*://')
        # remove versions not in keep list and not currently running or newly installed
        for version in $ALL_VERSIONS; do
            # always keep the newly installed version
            [ "$version" = "$CLI_VERSION" ] && continue
            # check if it's in the keep list (latest patch for its minor)
            echo "$KEEP_VERSIONS" | grep -qx "$version" && continue
            # check if it's the currently running version
            if [ -n "$RUNNING_VERSION" ] && [ "$version" = "$RUNNING_VERSION" ]; then
                log "Preserving running version: $version"
                continue
            fi
            # remove old version
            log "Removing old version: $version"
            rm -rf "$version"
        done
        cd "$DIR" || return
    fi
}

create_bin() {
    log "Creating executable in $DIR/$CMD"
    touch "$CMD"
    chmod u+x "$CMD"
    PYTHON_BIN=${PYTHON_BIN:-$DIR/active/bin/python3}
    "$PYTHON_BIN" -V > /dev/null 2>&1 || die "Python binary cannot be executed: $PYTHON_BIN"
    cat >"$CMD" <<EOF
#!/bin/sh
test -z "\${TRACE:-}" || set -x
DIR=\$(cd "\$(dirname "\$0")" && pwd)
test ! -d "\$DIR/run" || rm -rf "\$DIR/run"
test ! -L "\$DIR/active" || export FW_CLI_RUNNING_VERSION=\$(basename "\$(readlink "\$DIR/active")")
export FW_CLI_PYTHON_BIN=${FW_CLI_PYTHON_BIN:-}
export FW_CLI_INSTALL_DIR="\$DIR"
exec "$PYTHON_BIN" -Im fw_cli.main "\$@"
EOF
}

update_profile() {
    if echo "${SHELL:-}" | grep -q "/bash"; then
        PROFILE="$HOME/.bash_profile"
    elif echo "${SHELL:-}" | grep -q "/zsh"; then
        PROFILE="${ZDOTDIR:-$HOME}/.zshenv"
    else
        log "Skipping profile update (unsupported shell)"
        return
    fi
    PATH_UPDATE="export PATH=\"$DIR:\$PATH\""
    if grep -qx "$PATH_UPDATE" "$PROFILE" 2>/dev/null; then
        log "Skipping profile update (already updated)"
        return
    fi
    log "Updating profile $PROFILE for $SHELL"
    echo "$PATH_UPDATE" >>"$PROFILE"
    log "Start a new shell or source your profile to use '$CMD'"
}

cleanup() {
    EXIT_CODE=$?
    if [ "$EXIT_CODE" = 0 ]; then
        log "Installation complete"
    else
        err "Installation failed"
        test -n "${TRACE:-}" || rm -rf "$INST_DIR"
    fi
    exit "$EXIT_CODE"
}

test -t 1 && INFO="\033[1;32mINFO\033[0m" || INFO=INFO
test -t 1 && WARNING="\033[1;33mWARNING\033[0m" || WARNING=WARNING
test -t 1 && ERROR="\033[1;31mERROR\033[0m" || ERROR=ERROR
has() { which "$1" >/dev/null 2>&1; }
log() { printf >&2 "$INFO %b\n" "$*"; }
wrn() { printf >&2 "$WARNING %b\n" "$*"; }
err() { printf >&2 "$ERROR %b\n" "$*"; }
die() { err "$@"; exit 1; }
is_semver() { echo "$1" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+'; }
checksum() {
    set -- "$($SHASUM_BIN --help 2>&1 | grep -o -- --status || printf %s -s)" "$@"
    test "$SHASUM_BIN" = "shasum" && set -- -a256 "$@"
    $SHASUM_BIN -c "$@" >/dev/null 2>&1;
}
wget_dl() { wget -q "$@"; }
wget_fetch() { wget -qO - "$@"; }
curl_dl() { curl -fLSsO "$@"; }
curl_fetch() { curl -fLSs "$@"; }


main "$@"
