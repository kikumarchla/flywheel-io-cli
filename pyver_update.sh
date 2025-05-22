#!/usr/bin/env bash
# pyver_update.sh - (executable) update python patch version in PYTHON_VERSION
set -Eeuo pipefail
test -z "${DEBUG:-}" || set -x

PYVER_FILE="$PWD/PYTHON_VERSION"

FULL_VER=$(cat "$PYVER_FILE" | grep -Eo '^[0-9]+\.[0-9]+\.[0-9]+')
BASE_VER=$(echo "$FULL_VER" | grep -Eo '^[0-9]+\.[0-9]+')
if [[ -z "$BASE_VER" ]]; then
  echo "Could not read base Python version from PYTHON_VERSION"
  exit 1
fi
# Fetch the latest patch version from python.org (pre-release versions are excluded)
LATEST_VER=$(xh GET "https://www.python.org/api/v2/downloads/release/?is_published=true&pre_release=false&limit=1000" \
  | jq -r --arg base "$BASE_VER" '
      .[]
      | select(.name | test("^Python " + $base + "\\.\\d+$"))
      | .name
      | capture("Python (?<ver>\\d+\\.\\d+\\.\\d+)")["ver"]
    ' \
  | sort -V | tail -1)
if [[ -z "$LATEST_VER" ]]; then
  echo "Could not find latest patch version for $BASE_VER"
  exit 1
fi
if [[ "$(printf '%s\n' "$FULL_VER" "$LATEST_VER" | sort -V | tail -1)" == "$LATEST_VER" && "$LATEST_VER" != "$FULL_VER" ]]; then
  echo "$LATEST_VER" > "$PYVER_FILE"
  echo "Updated PYTHON_VERSION to $LATEST_VER"
  exit 0
else
  echo "PYTHON_VERSION is already up to date ($FULL_VER)"
  exit 0
fi
