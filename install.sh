#!/bin/sh
set -aeu
test -z "${TRACE:-}" || set -x

CLI_VERSION=${FW_CLI_VERSION:-latest}
PYTHON_BIN=${FW_CLI_PYTHON_BIN:-}
DIR=${FW_CLI_INSTALL_DIR:-"$HOME/.fw"}
DIST_DIR=$DIR/dist
INST_DIR=$DIR/inst
VERSION_DIR=$DIR/versions
PYTHON_DIR=$DIR/python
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
            test -n "$INSTALL_SCRIPT" || die "Failed to fetch install script from $INSTALL_SCRIPT_URL"
            exec sh -c "$($FETCH_CMD "$INSTALL_SCRIPT_URL")"
        fi
    fi
    DOWNLOAD_VERSION=$CLI_VERSION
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
    mkdir -p "$VERSION_DIR"
    cd "$DIR" || die "Cannot cd into $DIR"
    if [ -d "$VERSION_DIR/$CLI_VERSION" ]; then
        EXISTING_PYTHON_REF=$(cat "$VERSION_DIR/$CLI_VERSION/PYTHON_REF" 2>/dev/null || echo "")
        PYTHON_REF=""
        if [ -n "$PYTHON_BIN" ]; then
            PYTHON_REF="system:$PYTHON_BIN"
        elif [ "${EXISTING_PYTHON_REF#system:}" = "$EXISTING_PYTHON_REF" ]; then
            PYTHON_REF="$EXISTING_PYTHON_REF"
        fi
        if [ -n "$PYTHON_REF" ] && [ "$EXISTING_PYTHON_REF" = "$PYTHON_REF" ]; then
            log "Version $CLI_VERSION already installed, setting as active"
            rm -f "$DIR/active"
            ln -s "versions/$CLI_VERSION" "$DIR/active"
            create_bin
            test "${FW_CLI_UPDATE_PROFILE:-true}" != true || update_profile
            exit 0
        fi
        log "Python source changed, reinstalling $CLI_VERSION"
        rm -rf "${VERSION_DIR:?}/$CLI_VERSION"
    fi
    mkdir -p "$DIST_DIR" "$INST_DIR" "$PYTHON_DIR"
    download "fw-cli-$DOWNLOAD_VERSION-$PLATFORM.tar.gz"
    PYTHON_VERSION=$(cat "$INST_DIR/PYTHON_VERSION")
    if [ -n "$PYTHON_BIN" ]; then
        log "Using system Python: $PYTHON_BIN"
        PYTHON_EXEC=$PYTHON_BIN
        PYTHON_REF="system:$PYTHON_BIN"
    else
        PYTHON_INSTALL_DIR=$PYTHON_DIR/$PYTHON_VERSION-$PLATFORM
        if [ -d "$PYTHON_INSTALL_DIR" ]; then
            log "Using cached Python $PYTHON_VERSION ($PLATFORM)"
        else
            log "Downloading Python $PYTHON_VERSION ($PLATFORM)"
            mkdir -p "$PYTHON_INSTALL_DIR"
            download "python-$PYTHON_VERSION-$PLATFORM.tar.gz" "$PYTHON_INSTALL_DIR"
        fi
        PYTHON_EXEC=$PYTHON_INSTALL_DIR/bin/python3
        PYTHON_REF="$PYTHON_VERSION-$PLATFORM"
    fi
    install_cli_version
    create_bin
    test "${FW_CLI_UPDATE_PROFILE:-true}" != true || update_profile
    rm -rf "$DIST_DIR"
}

download() {(
    DEST=${2:-$INST_DIR}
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
    tar xzf "$DIST_DIR/$ARCHIVE" -C "$DEST"
)}

install_cli_version() {
    RUN_DIR=$VERSION_DIR/$CLI_VERSION
    mkdir -p "$RUN_DIR"
    log "Creating virtual environment for CLI $CLI_VERSION"
    "$PYTHON_EXEC" -m venv --without-pip "$RUN_DIR/venv"
    echo "$PYTHON_REF" > "$RUN_DIR/PYTHON_REF"
    PYTHON_MINOR=$(echo "$PYTHON_VERSION" | sed 's/\([0-9][0-9]*\.[0-9][0-9]*\).*/\1/')
    CLI_SITE_PACKAGES=$INST_DIR/lib/python${PYTHON_MINOR}/site-packages
    VENV_SITE_PACKAGES=$RUN_DIR/venv/lib/python${PYTHON_MINOR}/site-packages
    test -d "$CLI_SITE_PACKAGES" || die "Expected site-packages not found in $CLI_SITE_PACKAGES"
    log "Installing CLI and dependencies to virtual environment"
    cp -r "$CLI_SITE_PACKAGES"/* "$VENV_SITE_PACKAGES/"
    rm -rf "$INST_DIR"
    rm -f "$DIR/active"
    ln -s "versions/$CLI_VERSION" "$DIR/active"
    cleanup_old_versions
}

cleanup_old_versions() {
    test -d "$VERSION_DIR" || return
    cd "$VERSION_DIR" || return
    RUNNING_VERSION=${FW_CLI_RUNNING_VERSION:-}
    ALL_VERSIONS=$(find . -maxdepth 1 -type d -name "[0-9]*" | sed 's|^\./||' | sort -rV)
    MINOR_MAP=""
    for version in $ALL_VERSIONS; do
        minor=$(echo "$version" | sed 's/\([0-9][0-9]*\.[0-9][0-9]*\)\.[0-9].*/\1/')
        existing=$(echo "$MINOR_MAP" | grep "^$minor:" | sed "s/^$minor://")
        if [ -z "$existing" ]; then
            MINOR_MAP=$(printf "%s\n%s:%s" "$MINOR_MAP" "$minor" "$version")
        elif ! echo "$version" | grep -q '-' && echo "$existing" | grep -q '-'; then
            MINOR_MAP=$(echo "$MINOR_MAP" | sed "s|^$minor:$existing$|$minor:$version|")
        fi
    done
    KEEP_VERSIONS=$(echo "$MINOR_MAP" | sed 's/^[^:]*://')
    for version in $ALL_VERSIONS; do
        [ "$version" = "$CLI_VERSION" ] && continue
        echo "$KEEP_VERSIONS" | grep -qx "$version" && continue
        if [ -n "$RUNNING_VERSION" ] && [ "$version" = "$RUNNING_VERSION" ]; then
            log "Preserving running version: $version"
            continue
        fi
        log "Removing old version: $version"
        rm -rf "$version"
    done
    cd "$DIR" || return
    cleanup_python_cache
}

cleanup_python_cache() {
    test -d "$PYTHON_DIR" || return
    cd "$PYTHON_DIR" || return
    REFERENCED_PYTHONS=""
    test -d "$VERSION_DIR" || return
    for version_dir in "$VERSION_DIR"/*; do
        test -d "$version_dir" && test -f "$version_dir/PYTHON_REF" || continue
        python_ref=$(cat "$version_dir/PYTHON_REF")
        if [ "${python_ref#system:}" = "$python_ref" ]; then
            REFERENCED_PYTHONS=$(printf "%s\n%s" "$REFERENCED_PYTHONS" "$python_ref")
        fi
    done
    ALL_PYTHON_VERSIONS=$(find . -maxdepth 1 -type d -name "*-*" | sed 's|^\./||')
    for python_version in $ALL_PYTHON_VERSIONS; do
        echo "$REFERENCED_PYTHONS" | grep -qx "$python_version" && continue
        log "Removing unreferenced Python interpreter: $python_version"
        rm -rf "$python_version"
    done
    cd "$DIR" || return
}

create_bin() {
    log "Creating executable in $DIR/$CMD"
    touch "$CMD"
    chmod u+x "$CMD"
    PYTHON_BIN=${PYTHON_BIN:-$DIR/active/venv/bin/python}
    "$PYTHON_BIN" -V > /dev/null 2>&1 || die "Python binary cannot be executed: $PYTHON_BIN"
    cat >"$CMD" <<EOF
#!/bin/sh
main() {
    test -z "\${TRACE:-}" || set -x
    DIR=\$(cd "\$(dirname "\$0")" && pwd)
    test ! -d "\$DIR/run" || rm -rf "\$DIR/run"
    test ! -L "\$DIR/active" || export FW_CLI_RUNNING_VERSION=\$(basename "\$(readlink "\$DIR/active")")
    export FW_CLI_PYTHON_BIN=${FW_CLI_PYTHON_BIN:-}
    export FW_CLI_INSTALL_DIR="\$DIR"
    "$PYTHON_BIN" -Im fw_cli.main "\$@"
    EXIT_CODE=\$?
    UPDATE_TRIGGER="\$DIR/update-pending.sh"
    if [ -f "\$UPDATE_TRIGGER" ]; then
        mv "\$UPDATE_TRIGGER" "\$UPDATE_TRIGGER.running"
        "\$UPDATE_TRIGGER.running" "\$@"
        UPDATE_EXIT=\$?
        rm -f "\$UPDATE_TRIGGER.running"
        exit \$UPDATE_EXIT
    fi
    exit \$EXIT_CODE
}
main "\$@"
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
