#!/usr/bin/env bash
test -z "$TRACE" || set -x
set -euo pipefail

USAGE="Usage:
  install.sh [VERSION]

Download and install FLywheel CLI to \$FW_CLI_INSTALL_DIR\" [default: ~/.fw-cli]
The VERSION to install can be specified as an optional arg. [default: latest]
The 'fw' command is added to the \$PATH via the current user's shell profile.
"

DIST=${FW_CLI_DIST:-"https://storage.googleapis.com/flywheel-dist/fw-cli"}
DIR=${FW_CLI_INSTALL_DIR:-"$HOME/.fw-cli"}
DIST_DIR=$DIR/dist
INST_DIR=$DIR/inst
BIN_DIR=$DIR/bin

# TODO consider publishing on pypi
# TODO add dockerfile for an alternative distribution mechanism

main() {
    echo "$*" | grep -Eqvw "help|-h|--help" || { echo "$USAGE"; exit; }
    VERSION=${1:-latest}
    PLATFORM=$(uname -sm | tr "[:upper:]" "[:lower:]" | tr " " "-")
    echo "$PLATFORM" | grep -Eqx "linux-x86_64|darwin-x86_64" \
        || die "Unsupported platform: $PLATFORM"
    log "Detected platform $PLATFORM"
    log "Installing Flywheel CLI $VERSION to $DIR..."
    trap cleanup INT EXIT
    rm -rf "$INST_DIR"
    mkdir -p "$DIR" "$DIST_DIR" "$INST_DIR" "$BIN_DIR"
    cd "$DIR" || die "Cannot cd into $DIR"
    download "fw-cli-$VERSION-$PLATFORM.tar.xz"
    PYTHON_VERSION=$(cat "$INST_DIR/fw_cli/PYTHON_VERSION")
    download "cpython-$PYTHON_VERSION-$PLATFORM.tar.xz"
    cp -r "$INST_DIR/fw_cli/site-packages"/* "$INST_DIR/python/install/lib/python3.9/site-packages"
    rm -rf "$INST_DIR/fw_cli"
    create_bin
    update_profile
}

download() {(
    ARC=$1
    cd "$DIST_DIR" || die "Cannot cd into $DIST_DIR"

    log "Downloading $ARC.sha256"
    COLUMNS=80 curl -#fLSO "$DIST/$ARC.sha256"
    if shasum -csa256 "$ARC.sha256" 2>/dev/null; then
        log "Using cached $ARC"
    else
        log "Downloading $ARC"
        COLUMNS=80 curl -#fLSO "$DIST/$ARC"
        shasum -csa256 "$ARC.sha256"
    fi
    log "Extracting $ARC"
    tar xJf "$DIST_DIR/$ARC" -C "$INST_DIR"
)}

create_bin() {
    log "Creating executable in $DIR/bin/fw"
    touch bin/fw
    chmod +x bin/fw
    cat >bin/fw <<'EOF'
#!/usr/bin/env bash
test -z "$TRACE" || set -x
set -euo pipefail
DIR=$(cd "$(dirname $0)" && pwd)
DIR="$(dirname "$DIR")"
if [ -d "$DIR/inst" ]; then
    if [ -d "$DIR/run" ]; then
        rm -rf "$DIR/run.bkp"
        mv "$DIR/run" "$DIR/run.bkp"
    fi
    mv "$DIR/inst" "$DIR/run"
fi
PYTHON=$DIR/run/python/install/bin/python3
exec "$PYTHON" -I -m fw_cli.main "$@"
EOF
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
    PATH_UPDATE="export PATH=\"$DIR/bin:\$PATH\""
    if grep -qx "$PATH_UPDATE" "$PROFILE" 2>/dev/null; then
        log "Skipping profile update (already updated)"
        return
    fi
    log "Updating profile $PROFILE for $SHELL"
    echo "$PATH_UPDATE" >>"$PROFILE"
    log "Restart the shell or source your profile to enable the 'fw' command"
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


main "$@"
