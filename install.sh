#!/usr/bin/env bash
test -z "$TRACE" || set -x
set -euo pipefail

CLI_VERSION=latest
CMD=fw-beta
USAGE="Usage:
  curl https://storage.googleapis.com/flywheel-dist/fw-cli/$CLI_VERSION/install.sh | bash

Download and install Flywheel CLI beta to \$FW_CLI_INSTALL_DIR [default: ~/.fw]
The '$CMD' command is added to the \$PATH via the current user's shell profile.
"

SHA_CMD=$(which shasum &>/dev/null && echo "shasum -a256" || echo sha256sum)
DEPS="bash curl grep tar xz ${SHA_CMD%% *}"
DIST=${FW_CLI_DIST:-"https://storage.googleapis.com/flywheel-dist/fw-cli"}
DIR=${FW_CLI_INSTALL_DIR:-"$HOME/.fw"}
DIST_DIR=$DIR/dist
INST_DIR=$DIR/inst


main() {
    echo "$*" | grep -Eqvx "help|-h|--help" || { echo "$USAGE"; exit; }
    PLATFORM=$(uname -sm | tr "[:upper:]" "[:lower:]" | tr " " "-")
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
    download "fw-cli-$CLI_VERSION-$PLATFORM.tar.xz"
    PYTHON_VERSION=$(cat "$INST_DIR/PYTHON_VERSION")
    download "python-$PYTHON_VERSION-$PLATFORM.tar.xz"
    create_bin
    test "${FW_CLI_UPDATE_PROFILE:-true}" != true || update_profile
}

download() {(
    cd "$DIST_DIR" || die "Cannot cd into $DIST_DIR"
    ARC=$1
    ARC_SHA=$1.sha256
    if test -s "$ARC_SHA" && test -n "${MAKELEVEL:-}"; then
        log "Using cached $ARC_SHA"
    else
        log "Downloading $ARC_SHA"
        COLUMNS=80 curl -#fLSO "$DIST/$ARC_SHA"
    fi
    if checksum "$ARC_SHA"; then
        log "Using cached $ARC"
    else
        log "Downloading $ARC"
        COLUMNS=80 curl -#fLSO "$DIST/$ARC"
    fi
    log "Verifying $ARC_SHA"
    checksum "$ARC_SHA"
    log "Extracting $ARC"
    tar xJf "$DIST_DIR/$ARC" -C "$INST_DIR"
)}

create_bin() {
    log "Creating executable in $DIR/$CMD"
    touch "$CMD"
    chmod +x "$CMD"
    cat >"$CMD" <<'EOF'
#!/usr/bin/env bash
test -z "$TRACE" || set -x
set -euo pipefail
DIR=$(cd "$(dirname $0)" && pwd)
(cd "$DIR"; test ! -d inst || { rm -rf run && mv inst run; })
export FW_CLI_INSTALL_DIR=$DIR
exec "$FW_CLI_INSTALL_DIR/run/bin/python3" -Im fw_cli.main "$@"
EOF
}


update_profile() {
    # shellcheck disable=SC2088
    PATH_UPDATE="export PATH=\"$DIR:\$PATH\""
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
log() { printf "$INFO %b\n" "$*" >&2; }
err() { printf "$ERROR %b\n" "$*" >&2; }
die() { err "$@"; exit 1; }
checksum() { $SHA_CMD --check --status "$@" 2>/dev/null; }


main "$@"
