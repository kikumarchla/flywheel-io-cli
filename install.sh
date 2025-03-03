#!/bin/sh
test -z "$TRACE" || set -x
# shellcheck disable=SC3040
(set -o pipefail 2> /dev/null) && set -o pipefail

CLI_VERSION=${1:-latest}
CMD=fw-beta
USAGE="Usage:
  curl https://storage.googleapis.com/flywheel-dist/fw-cli/$CLI_VERSION/install.sh | bash

Download and install Flywheel CLI beta to \$FW_CLI_INSTALL_DIR [default: ~/.fw]
The '$CMD' command is added to the \$PATH via the current user's shell profile.
Optionally pass the python executable to the script with  -s -- latest <python-executabe>
"
SHA_CMD=$(which shasum > /dev/null 2>&1 && echo "shasum -a256" || echo sha256sum)
DEPS="sh grep tar ${SHA_CMD%% *}"
DIST=${FW_CLI_DIST:-"https://storage.googleapis.com/flywheel-dist/fw-cli"}
DIR=${FW_CLI_INSTALL_DIR:-"$HOME/.fw"}
DIST_DIR=$DIR/dist
INST_DIR=$DIR/inst
PYTHON=$2

main() {
    echo "$*" | grep -Eqvx "help|-h|--help" || { echo "$USAGE"; exit; }
    PLATFORM=$(uname -sm | tr "[:upper:]" "[:lower:]" | tr " " "-")
    # shellcheck disable=SC2143
    if [ -n "$(echo "$PLATFORM" | grep 'linux')" ] && [ -n "$(ldd /bin/ls | grep 'musl')" ]; then
        MUSL="musl"
    else
        MUSL=""
    fi
    if [ -n "$MUSL" ] && [ -z "$PYTHON" ]; then
        die "musl detected, please provide a Python executable"
    fi
    echo "$PLATFORM" | grep -Eqx "linux-(x86_64|aarch64)|darwin-(x86_64|arm64)" \
        || die "Unsupported platform: $PLATFORM"
    for DEP in $DEPS; do
        which "$DEP" >/dev/null || die "Missing required bin: $DEP"
    done

    log "Installing Flywheel CLI $CLI_VERSION ($PLATFORM) to $DIR..."
    trap cleanup INT EXIT
    rm -rf "$INST_DIR"
    mkdir -p "$DIST_DIR" "$INST_DIR"
    cd "$DIR" || die "Cannot cd into $DIR"
    if [ -n "$MUSL" ]; then
        download "fw-cli-$CLI_VERSION-wheel.tar.gz"
        WHL=$(find "$INST_DIR" -name "*.whl")
        $PYTHON -m pip install "$WHL"
        $PYTHON -m pip install -r "$INST_DIR/requirements.txt"
    else
        download "fw-cli-$CLI_VERSION-$PLATFORM.tar.gz"
        PYTHON_VERSION=$(cat "$INST_DIR/PYTHON_VERSION")
        download "python-$PYTHON_VERSION-$PLATFORM.tar.gz"
    fi
    create_bin
    test "${FW_CLI_UPDATE_PROFILE:-true}" != true || update_profile
}

download() {(
    cd "$DIST_DIR" || die "Cannot cd into $DIST_DIR"
    if which curl > /dev/null 2>&1; then
        DL_CMD="curl -#fLSO"
    elif which wget > /dev/null 2>&1; then
        DL_CMD="wget -q"
    else
        die "Could not find curl or wget"
    fi

    ARC=$1
    ARC_SHA=$1.sha256
    if test -s "$ARC_SHA" && test -n "${CI_COMMIT_SHA:-}"; then
        log "Using cached $ARC_SHA"
    else
        log "Downloading $ARC_SHA"
        echo "$DIST/$ARC_SHA"
        COLUMNS=80 exec_w_output "$DL_CMD $DIST/$ARC_SHA"
    fi
    if checksum "$ARC_SHA"; then
        log "Using cached $ARC"
    else
        log "Downloading $ARC"
        echo "$DIST/$ARC"
        COLUMNS=80 exec_wo_output "$DL_CMD $DIST/$ARC"
    fi
    log "Verifying $ARC_SHA"
    checksum "$ARC_SHA"
    log "Extracting $ARC"
    tar xzf "$DIST_DIR/$ARC" -C "$INST_DIR"
)}

create_bin() {
    log "Creating executable in $DIR/$CMD"
    touch "$CMD"
    chmod +x "$CMD"
    PYTHON_CMD=${PYTHON:-"\"\$FW_CLI_INSTALL_DIR/run/bin/python3\""}
    cat >"$CMD" <<'EOF'
#!/bin/sh
test -z "$TRACE" || set -x
DIR=$(cd "$(dirname $0)" && pwd)
(cd "$DIR"; test ! -d inst || { rm -rf run && mv inst run; })
export FW_CLI_INSTALL_DIR=$DIR
EOF
    echo "exec $PYTHON_CMD -Im fw_cli.main \"\$@\"" >>"$CMD"
}

update_profile() {
    # shellcheck disable=SC2088
    if echo "$SHELL" | grep -q "/bash"; then
        PROFILE="$HOME/.bash_profile"
    elif echo "$SHELL" | grep -q "/zsh"; then
        PROFILE="${ZDOTDIR:-$HOME}/.zshenv"
    else
        log "Skipping profile update (unsupported shell: $SHELL)"
        return
    fi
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
        rm -rf "$INST_DIR"
    fi
    exit "$EXIT_CODE"
}

test -t 1 || INFO=INFO && INFO="\033[1;32mINFO\033[0m"
test -t 1 || ERROR=ERROR && ERROR="\033[1;31mERROR\033[0m"
log() { printf >&2 "$INFO %b\n" "$*"; }
err() { printf >&2 "$ERROR %b\n" "$*"; }
die() { err "$@"; exit 1; }
checksum() { cmdout=$($SHA_CMD -c "$@" 2>&1); }
exec_w_output() {
    if ! $1; then
        exit 1
    fi
}
exec_wo_output() {
    cmdout=$($1 2>&1)
    # shellcheck disable=SC2181
    if [ $? -ne 0 ]; then
        die "$cmdout"
    fi
}

main "$@"
