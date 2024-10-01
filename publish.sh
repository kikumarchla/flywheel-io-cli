#!/usr/bin/env bash
set -Eeuo pipefail
. /qa-ci/scripts/utils.sh
test -z "${DEBUG:-}" || set -x

main() {
    echo "Building $1"
    export FORCE_COLOR=1
    install_deps
    make "$1"
    cd dist
    ls
    for FILE in $(find . -type f \( -name '*.tar.xz' -or -name '*.zip' \) | sed -E 's|^./||' | sort); do
        FILE_SHA=$FILE.sha256
        curl -fLSs "$FLYWHEEL_DIST_URL/$FILE_SHA" >"/tmp/$FILE_SHA" 2>/dev/null || :
        if diff -q "$FILE_SHA" "/tmp/$FILE_SHA" >/dev/null; then
            log "Skipping $FILE (SHA matches)"
        else
            test -s "/tmp/$FILE_SHA" && ACTION=Overwriting || ACTION=Uploading
            log "$ACTION $FLYWHEEL_DIST_URL/$FILE"
            gs cp "$FILE*" "$FLYWHEEL_DIST"
            gs acl ch -u AllUsers:R "$FLYWHEEL_DIST/$FILE*"
        fi
    done
    INSTALLERS=$CI_COMMIT_REF_NAME
    if [[ "$CI_COMMIT_REF_NAME" = "$CI_DEFAULT_BRANCH" ]]; then
        INSTALLERS=latest  # main -> latest (assumes no ci reruns on older commits)
    elif [[ "$CI_COMMIT_REF_NAME" = "$CI_COMMIT_TAG" ]]; then
        vadd_newer() { verlt "$CI_COMMIT_TAG" "$(vget "$1")" || INSTALLERS+=" $1"; }
        vadd_newer "${CI_COMMIT_TAG%.*}"  # 1.2.3 -> 1.2 (if existing 1.2 <= 1.2.3)
        vadd_newer stable                 # 1.2.3 -> stable (if existing stable <= 1.2.3)
    fi
    for INSTALLER in $INSTALLERS; do
	# install.sh for darwin/linux
        log "Uploading $FLYWHEEL_DIST_URL/$INSTALLER/install.sh"
        gs cp install.sh "$FLYWHEEL_DIST/$INSTALLER/install.sh"
        gs acl ch -u AllUsers:R "$FLYWHEEL_DIST/$INSTALLER/install.sh"

	# install.ps1 for windows
        log "Uploading $FLYWHEEL_DIST_URL/$INSTALLER/install.ps1"
        gs cp install.sh "$FLYWHEEL_DIST/$INSTALLER/install.ps1"
        gs acl ch -u AllUsers:R "$FLYWHEEL_DIST/$INSTALLER/install.ps1"
    done
}

install_deps() {
    which cargo &>/dev/null || install_cargo
    which gsutil &>/dev/null || pip install gsutil
}

install_cargo() {(
    cd /etc/apt/apt.conf.d
    rm -f docker-clean
    echo >cache "dir::cache        $APT_CACHE_DIR;"
    echo >cache "dir::state::lists $APT_CACHE_DIR/lists;"
    mkdir -p "$APT_CACHE_DIR"/{archives,lists}/partial
    apt-get update
    apt-get install -qy --no-install-recommends cargo
)}

vget() {
    curl -fLSs "$FLYWHEEL_DIST_URL/$1/install.sh" \
        | grep -E "^CLI_VERSION=" \
        | sed -E "s/CLI_VERSION=//" \
        || echo "0.0.0"
}

gs() {
    gsutil \
      -o "Credentials:gs_service_key_file=$GOOGLE_APPLICATION_CREDENTIALS" \
      -h "Cache-Control:no-cache,max-age=0" -m "$@"
}

main "$@"
