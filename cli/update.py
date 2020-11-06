"""CLI update helpers."""
import hashlib
import logging
import shutil
import sys
import tarfile
import typing as t
from pathlib import Path

import semver

from cli.net import get_http_client

GITLAB_PROJECT_URL = "https://gitlab.com/api/v4/projects/21215247"
DIST_URL = "https://storage.googleapis.com/flywheel-dist"

log = logging.getLogger(__name__)

CHUNKSIZE = 8 << 20

FW_SH = """
#!/usr/bin/env bash
set -euo pipefail

export LD_LIBRARY_PATH=
export FW_CLI_INSTALL_DIR={install_dir}

LIB_DIR=$FW_CLI_INSTALL_DIR/lib
LIB_UPDATE_DIR=$FW_CLI_INSTALL_DIR/update/lib
PYTHON_DIR=$FW_CLI_INSTALL_DIR/python
PYTHON_UPDATE_DIR=$FW_CLI_INSTALL_DIR/update/python
CLI_MAIN=$LIB_DIR/cli/cli/main.py
PYTHON_BIN=$PYTHON_DIR/install/bin/python3.8

main() {{
    if [ -d "$LIB_UPDATE_DIR" ]; then
        rm -r "$LIB_DIR"
        mv "$LIB_UPDATE_DIR" "$LIB_DIR"
    fi
    if [ -d "$PYTHON_UPDATE_DIR" ]; then
        rm -r "$PYTHON_DIR"
        mv "$PYTHON_UPDATE_DIR" "$PYTHON_DIR"
    fi

    if [ ! -d "$FW_CLI_INSTALL_DIR/update" ]; then
        rm -r "$FW_CLI_INSTALL_DIR/update"
    fi

    "$PYTHON_BIN" -I "$CLI_MAIN" "$@"
    exit 0
}}

main "$@"
"""


def update_cli(install_dir: str, version: str) -> None:
    """Update/downgrade CLI to the specified version."""
    install_path: Path = Path(install_dir).expanduser()
    cache_dir = install_path / "cache"
    bin_dir = install_path / "bin"
    update_dir = install_path / "update"

    install_path.mkdir(exist_ok=True)
    cache_dir.mkdir(exist_ok=True)
    bin_dir.mkdir(exist_ok=True)

    # remove previous update dir
    if update_dir.exists():
        shutil.rmtree(update_dir)  # pragma: no cover

    update_dir.mkdir(exist_ok=True)

    try:
        download_and_extract_archive(
            f"fw-cli/{version}/cli-{version}-{sys.platform}-x86_64.tar.gz",
            update_dir / "lib",
            cache_dir,
        )

        with open(update_dir / "lib/cli/PYTHON_VERSION", "r") as file:
            python_version = file.read().strip()

        download_and_extract_archive(
            (
                f"dependencies/cpython-{python_version}"
                f"/cpython-{python_version}-{sys.platform}-x86_64.tar.gz"
            ),
            update_dir,
            cache_dir,
        )
    except Exception:
        if update_dir.exists():
            shutil.rmtree(update_dir)
        raise

    make_bin(install_path, bin_dir)


def download_and_extract_archive(path: str, dst_dir: Path, cache_dir: Path) -> None:
    """Download and extract the given archive.

    If the archive already exists in the cache dir and its
    sha256sum macthes with the fetched one then the archive
    from the cache will be used.
    """
    client = get_http_client(baseurl=DIST_URL)
    archive_name = Path(path).name
    download_dst = cache_dir / Path(archive_name)
    download = True

    if download_dst.exists():
        log.debug(f"{download_dst} already exists")
        resp = client.get(f"/{path}.sha256sum", raw=True)
        resp.raise_for_status()
        if resp.text.strip() == calc_sha256_sum(download_dst):
            download = False
        else:
            log.debug(f"sha256sum mismatch: {path} - {download_dst}")

    if download:
        with client.get(f"/{path}", raw=True, stream=True) as resp:
            resp.raise_for_status()
            with open(download_dst, "wb") as file:
                for chunk in resp.iter_content(chunk_size=CHUNKSIZE):
                    file.write(chunk)

    with tarfile.open(download_dst, mode="r:gz") as tar:
        tar.extractall(dst_dir)


def make_bin(install_dir: Path, bin_dir: Path) -> None:
    """Create CLI binary."""
    with open(f"{bin_dir}/fw", "w") as file:
        file.write(FW_SH.format(install_dir=install_dir).lstrip())


def get_latest_compatible_version(version: str):
    """Get latest compatible CLI version.

    Returns a release tag the fulfills the following conditions:
    - major <= expected.major
    - minor <= extpected.minor
    This ensures that we always use the latest patch version.
    """
    expected_ver = semver.VersionInfo.parse(version)

    for ver in iter_versions():
        if ver.major <= expected_ver.major and ver.minor <= expected_ver.minor:
            return ver

    return None


def iter_versions(allow_prerelease: bool = False) -> t.Iterable[semver.VersionInfo]:
    """Iterate through all available CLI versions.

    It returns versions sorted in DESC order.
    """
    client = get_http_client(baseurl=GITLAB_PROJECT_URL)

    def get_page(page, page_size):
        return client.get(
            "/repository/tags",
            params=dict(order_by="name", page=page, per_page=page_size),
        )

    page = 1
    page_size = 100  # Gitlab max page size is 100
    while True:
        tags = get_page(page, page_size)
        for tag in tags:
            try:
                ver = semver.VersionInfo.parse(tag["name"])
            except ValueError:
                log.debug(f"Skipped invalid semver: {tag['name']}")
                continue
            if ver.prerelease and not allow_prerelease:
                continue
            yield ver
        if len(tags) < page_size:
            break
        page += 1


def calc_sha256_sum(path: Path) -> str:
    """Calculate sha256sum for a given file."""
    sha256_hash = hashlib.sha256()
    with open(path, "rb") as file:
        for byte_block in iter(lambda: file.read(CHUNKSIZE), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()
