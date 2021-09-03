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
into a tar.gz under 'dist/archives' directory.

Currently supported platforms:
    linux-x86_64
    darwin-x86_64

Example:
    $0 linux-x86_64 darwin-x86_64
"

export PIP_CACHE_DIR=dist/cache/pip
# enable caching
export PIP_NO_CACHE_DIR=""
ARCHIVES_DIR=dist/archives
WHEEL_CACHE_DIR=dist/cache/wheels
CI_COMMIT_REF_NAME=${CI_COMMIT_REF_NAME:-local}

main() {
    echo "${1:-}" | grep -Eqx "help|-h|--help" && echo "$USAGE" && exit 0

    trap clean_up INT EXIT

    if [ -d "$ARCHIVES_DIR" ]; then
        rm -r "$ARCHIVES_DIR"
    fi
    mkdir -p "$ARCHIVES_DIR" "$PIP_CACHE_DIR" "$WHEEL_CACHE_DIR"

    build_cli_wheel

    for PLATFORM in "$@"; do
        build $PLATFORM
    done

    exit 0
}

build() {
    PLATFORM=$1
    DIST_DIR=dist/$PLATFORM
    TARGET_DIR=$DIST_DIR/cli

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

    create_archive
}


build_cli_wheel() {
    log "Build wheel for CLI ..."
    # first update the version so we can use importlib.metadata to determine
    # cli version in runtime
    if [ -z "${CI_COMMIT_TAG:-}" ]; then
        # if not tag specified update version in pyproject.toml
        # to contain branch name a short commit sha
        # to make easily identifiable which version is installed
        BUILD=$CI_COMMIT_REF_NAME.${CI_COMMIT_SHORT_SHA:-dev}
        log "Update version in pyproject.toml with build information $BUILD ..."

        cp pyproject.toml pyproject.toml.bak
        <pyproject.toml.bak \
        sed -E "s/version = \"([^\"]*)\"/version = \"\1+$BUILD\"/" > pyproject.toml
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
        --find-links "$WHEEL_CACHE_DIR" \
        --target "$TARGET_DIR/site-packages" \
        --platform "$WHEEL_PLATFORM" \
        --no-deps
}

create_archive() {
    ARCHIVE_NAME=cli-latest-$PLATFORM.tar.gz
    log "Create archive $ARCHIVE_NAME ..."
    tar czf "$ARCHIVES_DIR/$ARCHIVE_NAME" -C "$DIST_DIR" cli
<<<<<<< HEAD
    shasum -a 256 "$ARCHIVES_DIR/$ARCHIVE_NAME" \
        | cut -d" " -f1 > "$ARCHIVES_DIR/$ARCHIVE_NAME.sha256"
=======
>>>>>>> d79b63d38acc59dc6a9ca010e9be57f4595424f2
    log "Archive saved at $ARCHIVES_DIR/$ARCHIVE_NAME"
    VERSION=$(get_version)
    VERSION_ARCHIVE_NAME=cli-$VERSION-$PLATFORM.tar.gz
    log "Create archive $VERSION_ARCHIVE_NAME ..."
    cp "$ARCHIVES_DIR/$ARCHIVE_NAME" "$ARCHIVES_DIR/$VERSION_ARCHIVE_NAME"
<<<<<<< HEAD
    cp "$ARCHIVES_DIR/$ARCHIVE_NAME.sha256" "$ARCHIVES_DIR/$VERSION_ARCHIVE_NAME.sha256"
=======
    (
        cd "$ARCHIVES_DIR";
        shasum -a 256 "$ARCHIVE_NAME" > "$ARCHIVE_NAME.sha256sum"
        shasum -a 256 "$VERSION_ARCHIVE_NAME" > "$VERSION_ARCHIVE_NAME.sha256sum"
    )
>>>>>>> d79b63d38acc59dc6a9ca010e9be57f4595424f2
}

clean_up() {
    EXIT_CODE=$?
    # restore the original pyproject.toml and exit
    if [ -f pyproject.toml.bak ]; then
        mv pyproject.toml.bak pyproject.toml
    fi
    exit $EXIT_CODE
}

get_version() {
    grep -E "^version = " pyproject.toml 2>/dev/null | sed -E 's/.*"(.*)"/\1/'
}

log() { printf "\e[32mINFO\e[0m %s\n" "$*" >&2; }
err() { printf "\e[31mERRO\e[0m %s\n" "$*" >&2; }
die() { err "$@"; exit 1; }

main "$@"
