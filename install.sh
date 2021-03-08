#!/usr/bin/env bash
test -z "$TRACE" || set -x
test -t 1 || PIPED=1
set -euo pipefail

INSTALL_DIR=${FW_CLI_INSTALL_DIR:-"$HOME/.fw"}
BIN_DIR=$INSTALL_DIR/bin

USAGE="Usage:
    $0 [VERSION]

Download and install FLywheel CLI and its dependencies.

Everything including the dependencies will be installed at \"$INSTALL_DIR\".
Use the 'FW_CLI_INSTALL_DIR' environment variable to override the install directory.

The 'fw' command will be located at \"$BIN_DIR\".

This path will be added to your 'PATH' environment variable by
modifying existing profile files:
    - $HOME/.profile
    - $HOME/.bash_profile
    - ${ZDOTDIR:-$HOME}/.zshrc

Supported Operating Systems:
    - OSX 10.10+
    - Fedora 21+
    - RHEL/CentOS 7+
    - openSUSE 13.2+
    - Debian 8+ (Jessie)
    - Ubuntu 14.04+

For linux systems glibc 2.19+ is required.

Example:
    $0 0.1.0
"

DIST_URL=https://storage.googleapis.com/flywheel-dist

CACHE_DIR=$INSTALL_DIR/cache
LIB_DIR=$INSTALL_DIR/lib
LIB_BACKUP_DIR=$INSTALL_DIR/lib-backup
PYTHON_DIR=$INSTALL_DIR/python
PYTHON_BACKUP_DIR=$INSTALL_DIR/python-backup

main() {
    echo "${1:-}" | grep -Eqx "help|-h|--help" && echo "$USAGE" && exit 0

    trap clean_up INT EXIT

    VERSION=$1
    PLATFORM=$(get_platform)
    log "Installing Flywheel CLI $VERSION to $INSTALL_DIR ..."

    # backup currrent installation
    create_backup

    # get cli tar.gz
    download_and_extract_archive "$DIST_URL/fw-cli/$VERSION" "cli-$VERSION-$PLATFORM.tar.gz" "$LIB_DIR"

    # get the required python version for the CLI
    PYTHON_VERSION=$(cat "$LIB_DIR/cli/PYTHON_VERSION")
    PYTHON_DEP_BASE_URL=$DIST_URL/dependencies/cpython-$PYTHON_VERSION
    PYTHON_ARCHIVE_NAME=cpython-$PYTHON_VERSION-$PLATFORM.tar.gz
    download_and_extract_archive "$PYTHON_DEP_BASE_URL" "$PYTHON_ARCHIVE_NAME" "$INSTALL_DIR"

    remove_backup

    create_bin

    update_path

    success "Successfully installed Flywheel CLI to $INSTALL_DIR"
    exit 0
}

get_platform() {
    local PLATFORM
    PLATFORM=$(uname -sm | tr "[:upper:]" "[:lower:]" | tr " " "-")
    echo "$PLATFORM" | grep -E "^(linux-x86_64|darwin-x86_64)$" \
        || die "Unsupported platform: $PLATFORM"
}

create_backup() {
    if [ -d "$LIB_DIR" ]; then
        move_dir "$LIB_DIR" "$LIB_BACKUP_DIR"
    fi
    if [ -d "$PYTHON_DIR" ]; then
        move_dir "$PYTHON_DIR" "$PYTHON_BACKUP_DIR"
    fi
}

download_and_extract_archive() {
    BASE_URL=$1
    ARCHIVE_NAME=$2
    DST_DIR=$3

    mkdir -p "$CACHE_DIR" "$DST_DIR"

    SHA256SUM=$(curl -fs --show-error "$BASE_URL/$ARCHIVE_NAME.sha256sum")
    if  echo "$SHA256SUM  $CACHE_DIR/$ARCHIVE_NAME" | shasum -a 256 -c > /dev/null 2>&1; then
        log "Using $ARCHIVE_NAME from cache ..."
    else
        log "Downloading $ARCHIVE_NAME ..."
        (cd "$CACHE_DIR" && curl -fsO --show-error "$BASE_URL/$ARCHIVE_NAME")
    fi

    tar xzf "$CACHE_DIR/$ARCHIVE_NAME" -C "$DST_DIR"
}

remove_backup() {
    if [ -d "$LIB_BACKUP_DIR" ]; then
        rm -r "$LIB_BACKUP_DIR"
    fi
    if [ -d "$PYTHON_BACKUP_DIR" ]; then
        rm -r "$PYTHON_BACKUP_DIR"
    fi
}

create_bin() {
    mkdir -p "$BIN_DIR"

    cat >"$BIN_DIR/fw" << EOF
#!/usr/bin/env bash
set -euo pipefail
export FW_CLI_INSTALL_DIR=$INSTALL_DIR
CLI_MAIN=$INSTALL_DIR/lib/cli/cli/main.py
PYTHON_BIN=$INSTALL_DIR/python/install/bin/python3.8

main() {
    "\$PYTHON_BIN" -I "\$CLI_MAIN" "\$@"
    exit 0
}

main "\$@"
EOF

    chmod +x "$BIN_DIR/fw"
}

update_path() {
    local UPDATE="export PATH=\"$BIN_DIR:\$PATH\""

    for PROFILE in "$HOME/.profile" "$HOME/.bash_profile" "${ZDOTDIR:-$HOME}/.zshrc"; do
        if [ ! -f "$PROFILE" ]; then
            continue
        fi

        local CONTENT
        CONTENT=$(cat "$PROFILE")

        if [[ ! "$CONTENT" == *"$UPDATE"* ]]; then
            printf "\n%s\n" "$UPDATE" >> "$PROFILE"
            log "Updated $PROFILE with $UPDATE"
        fi
    done
}

move_dir() {
    SRC_DIR=$1
    DST_DIR=$2

    if [ -d "$DST_DIR" ]; then
        rm -r "$DST_DIR"
    fi

    mv "$SRC_DIR" "$DST_DIR"
}

clean_up() {
    EXIT_CODE=$?
    if [ ! "$EXIT_CODE" = 0 ]; then
        err "Error happend during the installation"
        if [ -d "$LIB_BACKUP_DIR" ]; then
            log "Restore $LIB_DIR from backup ..."
            move_dir "$LIB_BACKUP_DIR" "$LIB_DIR"
        fi
        if [ -d "$PYTHON_BACKUP_DIR" ]; then
            log "Restore $PYTHON_DIR from backup ..."
            move_dir "$PYTHON_BACKUP_DIR" "$PYTHON_DIR"
        fi
    fi
    exit $EXIT_CODE
}

log() { printf "%b\n" "$@"; }

err() {
    if [ -z "${PIPED:-}" ]; then
        log "\033[1;31m$*\033[0m"
    else
        log "Error: $*"
    fi
} >&2

die() { err "$@"; exit 1; } >&2

success() {
    if [ -z "${PIPED:-}" ]; then
        log "\033[1;32m$*\033[0m"
    else
        log "$@"
    fi
}

main "$@"
