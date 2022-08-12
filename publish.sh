#!/usr/bin/env bash
test -z "${QA_CI_DEBUG:-}" || set -x
set -eEuo pipefail
. /qa-ci/scripts/base.sh

main() {
    make
    pip show gsutil &>/dev/null || pip install gsutil
    cd dist
    for FILE in $(find . -type f -name '*.tar.xz' | sed -E 's|^./||' | sort); do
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
    INSTALLERS=${CI_COMMIT_REF_NAME/$CI_DEFAULT_BRANCH/latest}
    if echo "$CI_COMMIT_TAG" | grep -Eqx "[0-9]+\.[0-9]+\.[0-9]"; then
        STABLE=$(curl -fLSs "$FLYWHEEL_DIST_URL/stable/install.sh" \
            | grep -E "^CLI_VERSION=" | sed "s/CLI_VERSION=//")
        NEWER=$(echo -e "$CI_COMMIT_TAG\n$STABLE" | sort -V | tail -1)
        test "$STABLE" = "$NEWER" || INSTALLERS+=" stable"
    fi
    for INSTALLER in $INSTALLERS; do
        log "Uploading $FLYWHEEL_DIST_URL/$INSTALLER/install.sh"
        gs cp install.sh "$FLYWHEEL_DIST/$INSTALLER/install.sh"
        gs acl ch -u AllUsers:R "$FLYWHEEL_DIST/$INSTALLER/install.sh"
    done
}

gs() {
    gsutil \
      -o "Credentials:gs_service_key_file=$GOOGLE_APPLICATION_CREDENTIALS" \
      -h "Cache-Control:no-cache,max-age=0" -m "$@"
}

main "$@"
