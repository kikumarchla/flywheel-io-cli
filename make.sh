#!/usr/bin/env bash
test -z "$TRACE" || set -x
set -euo pipefail

USAGE="Usage:
    $0 [PLATFORM]...

Create distribution archive for the CLI. This script uses
'poetry export' to get the requirement for the CLI and
pip install to download and put those dependencies into
a vendor folder. It downloads the platform specific wheels
for the dependencies. For linux it uses 'manylinux2014_x86_64'
wheels and for darwin 'macosx_10_10_x86_64' wheels.

At the and it will put the CLI itself and the vendor dependencies
into a tar.xz under 'dist/archives' directory.

Currently supported platforms:
    linux-x86_64
    darwin-x86_64

Example:
    $0 linux-x86_64 darwin-x86_64
"

ARCHIVES_DIR=dist/archives
CI_COMMIT_REF_NAME=${CI_COMMIT_REF_NAME:-local}
CI_COMMIT_SHORT_SHA=${CI_COMMIT_SHORT_SHA:-dev}
KEY_COMMIT=$CI_COMMIT_REF_NAME.$CI_COMMIT_SHORT_SHA

main() {
    echo "${1:-}" | grep -Eqx "help|-h|--help" && echo "$USAGE" && exit 0

    trap clean_up INT EXIT

    if [ -d "$ARCHIVES_DIR" ]; then
        rm -r "$ARCHIVES_DIR"
    fi
    mkdir -p "$ARCHIVES_DIR"

    build_cli_wheel

    for PLATFORM in "$@"; do
        build $PLATFORM
    done

    exit 0
}

build() {
    PLATFORM=$1
    DIST_DIR=dist/$PLATFORM
    TARGET_DIR=$DIST_DIR/fw_cli

    log "Build cli for $PLATFORM ..."

    if [ "$PLATFORM" == linux-x86_64 ]; then
        WHEEL_PLATFORM=manylinux2014_x86_64
    elif [ "$PLATFORM" == darwin-x86_64 ]; then
        WHEEL_PLATFORM=macosx_10_10_x86_64
    else
        die "Unsupported platform: $PLATFORM"
    fi

    # cleanup old build
    if [ -d "$DIST_DIR" ]; then
        rm -r "$DIST_DIR"
    fi
    mkdir -p "$DIST_DIR" "$TARGET_DIR"

    export_requirements

    add_vendor_dependencies

    # install cli itself to the target dir
    poetry run pip install "dist/$WHEEL" \
        --target "$TARGET_DIR/site-packages" \
        --no-deps \
        --upgrade

    ARCHIVE=$(get_archive_name "$CI_COMMIT_REF_NAME")
    create_archive "$ARCHIVE"
    test -z "${CI_COMMIT_TAG:-}" || return 0
    test "$CI_COMMIT_REF_NAME" = "${CI_DEFAULT_BRANCH:-}" || return 0
    log "Create archive $KEY_COMMIT ..."
    cp "$ARCHIVE" "$(get_archive_name "$KEY_COMMIT")"
    log "Create archive latest ..."
    cp "$ARCHIVE" "$(get_archive_name latest)"
}


build_cli_wheel() {
    log "Build wheel for CLI ..."
    # first update the version so we can use importlib.metadata to determine
    # cli version in runtime
    if [ -z "${CI_COMMIT_TAG:-}" ]; then
        # if not tag specified update version in pyproject.toml
        # to contain branch name a short commit sha
        # to make easily identifiable which version is installed
        log "Update version in pyproject.toml with build information $KEY_COMMIT ..."

        cp pyproject.toml pyproject.toml.bak
        <pyproject.toml.bak \
        sed -E "s/version = \"([^\"]*)\"/version = \"\1+$KEY_COMMIT\"/" > pyproject.toml
    fi

    WHEEL=$(poetry build -f wheel | sed -nE "s/.*Built (.*)/\1/p")

    # restore original pyproject.toml
    if [ -f pyproject.toml.bak ]; then
        mv pyproject.toml.bak pyproject.toml
    fi
}

export_requirements() {
    log "Export requirements ..."
    poetry export --without-hashes -f requirements.txt \
        | sed "s/-e //" > "$TARGET_DIR/requirements.txt"
    cp PYTHON_VERSION "$TARGET_DIR/PYTHON_VERSION"
}

add_vendor_dependencies() {
    log "Add vendor dependencies to $TARGET_DIR/site-packages ..."
    poetry run pip install \
        -r "$TARGET_DIR/requirements.txt" \
        --target "$TARGET_DIR/site-packages" \
        --platform "$WHEEL_PLATFORM" \
        --no-deps
}

create_archive() {
    log "Create archive $1 ..."
    XZ_OPT=-9 tar cJf "$1" -C "$DIST_DIR" fw_cli
    log "Archive saved at $1"
}

get_archive_name() { echo "$ARCHIVES_DIR/fw-cli-$1-$PLATFORM.tar.xz"; }

clean_up() {
    EXIT_CODE=$?
    # restore the original pyproject.toml and exit
    if [ -f pyproject.toml.bak ]; then
        mv pyproject.toml.bak pyproject.toml
    fi
    exit $EXIT_CODE
}

log() { printf "\e[32mINFO\e[0m %s\n" "$*" >&2; }
err() { printf "\e[31mERRO\e[0m %s\n" "$*" >&2; }
die() { err "$@"; exit 1; }

main "$@"
