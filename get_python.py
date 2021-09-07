#!/usr/bin/env python3
"""Repack/optimize python standalone package."""

import json
import logging
import re
import shutil
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import requests
import typer
import zstandard
from fw_http_client import HttpClient
from fw_logging import setup_logging

setup_logging()

log = logging.getLogger("get_python_binary")

REMOVE_EXTENSION = [
    "_ctypes_test",
    "_curses_panel",
    "_dbm",
    "_gdbm",
    "_testbuffer",
    "_testcapi",
    "_testimportmultiple",
    "_testmultiphase",
    "_tkinter",
    "nis",
    "xxlimited",
]
REMOVE_MODULES = [
    "ensurepip",
    "tkinter",
    "lib2to3",
    "idlelib",
    "pydoc_data",
    "unittest",
    "test",
    "turtledemo",
]
REMOVE_PATH = [
    "**/_ctypes_test*.so",
    "**/_testbuffer*.so",
    "**/_testcapi.*.so",
    "**/_testimportmultiple.*.so",
    "**/_testmultiphase.*.so",
    "**/xxlimited.*.so",
    "**/_xxsubinterpreters.*.so",
    "**/_xxtestfuzz.*.so",
    "**/bin/2to3",
    "**/bin/2to3-3.9",
    "**/bin/idle3",
    "**/bin/idle3.9",
    "**/bin/pip",
    "**/bin/pip3",
    "**/bin/pip3.9",
    "**/bin/pydoc3",
    "**/bin/pydoc3.9",
    "**/bin/python3.9-config",
    "**/bin/python3-config",
    "**/PYTHON.json",
    "*/build",
]


def get_best_candidates(version):
    """Get the best candidate for version."""
    platform_regex = {
        "darwin": "cpython-"
        + re.escape(version)
        + r"-x86_64-apple-darwin-pgo\+lto-[0-9T]+\..*",
        "linux": "cpython-"
        + re.escape(version)
        + r"-x86_64-unknown-linux-gnu-pgo\+lto-[0-9T]+\..*",
    }

    def match_platform(name, candidates):
        for platform, regex in platform_regex.items():
            if re.match(regex, name) and not candidates[platform]:
                candidates[platform] = {
                    "name": name,
                    "url": url,
                }

    client = HttpClient()
    data = client.get(
        "https://api.github.com/repos/indygreg/python-build-standalone/releases"
    )
    candidates = dict.fromkeys(platform_regex.keys())

    for release in data:
        for asset in release.get("assets", {}):
            name = asset.get("name")
            url = asset.get("browser_download_url")
            if name and url:
                match_platform(name, candidates)
                if None not in candidates.values():
                    return candidates

    # could not find a candidate platform
    empty_platforms = [key for key, value in candidates.items() if not value]
    log.error(f"Could not get candidate for {','.join(empty_platforms)}")
    sys.exit(1)


def download_and_extract_candidate(out_dir, platform, candidate):
    """Download and extract package."""
    out_file_path = out_dir / candidate.get("name")
    extracted_path = out_dir / f"extracted_{platform}"

    response = requests.get(candidate.get("url"), stream=True)
    with open(out_file_path, "wb") as out_file:
        for chunk in response.iter_content(chunk_size=2 << 12):
            out_file.write(chunk)

    if out_file_path.name.endswith("tar.zst"):
        extract_zst(out_file_path, extracted_path)
    else:
        log.error("Not tar.zst file")
        sys.exit(1)

    out_file_path.unlink()
    return extracted_path


def extract_zst(archive, out_path):
    """Extract zstandard package."""
    archive = Path(archive).expanduser()
    out_path = Path(out_path).expanduser().resolve()
    dctx = zstandard.ZstdDecompressor()

    with tempfile.TemporaryFile(suffix=".tar") as ofh:
        with archive.open("rb") as ifh:
            dctx.copy_stream(ifh, ofh)
        ofh.seek(0)
        with tarfile.open(fileobj=ofh) as z:
            z.extractall(out_path)


def cleanup_package(package_path):  # pylint: disable=too-many-locals, too-many-branches
    """Remove unnecessary files from package."""
    build_info = None
    build_dir = None
    for file in package_path.glob("**/PYTHON.json"):
        build_dir = file.parent
        with open(file, "r", encoding="utf-8") as fp:
            build_info = json.load(fp)

    if not build_info or not build_dir:
        log.error("Could nor find/parse PYTHON.json")
        sys.exit(1)

    # remove extensions
    for extension in REMOVE_EXTENSION:
        details = build_info.get("build_info", {}).get("extensions", {}).get(extension)
        if not details:
            log.warning(f"extension '{extension}' not found")
            continue

        for detail in details:
            for obj in detail.get("objs", []):
                (build_dir / obj).unlink()

            for obj in detail.get("license_paths", []):
                (build_dir / obj).unlink()
        log.info(f"removed '{extension}' extension")

    # remove modules
    module_paths = [
        (build_dir / build_info.get("python_paths", {}).get("stdlib")),
        (build_dir / build_info.get("python_paths", {}).get("purelib")),
        (build_dir / build_info.get("python_paths", {}).get("platlib")),
    ]

    for module in REMOVE_MODULES:
        found = False
        for m_dir in module_paths:
            path = Path(m_dir, module)
            if path.is_dir():
                shutil.rmtree(path)
                found = True
                break
        if not found:
            log.warning(f"module {path.relative_to(package_path)} not found")
        else:
            log.info(f"removed {path.relative_to(package_path)} module")

    # remove test packages
    tests = build_info.get("python_stdlib_test_packages", [])
    for test in tests:
        t_dir = Path(*test.split("."))
        for m_dir in module_paths:
            path = m_dir / t_dir
            if path.is_dir():
                shutil.rmtree(path)
                log.info(f"removed {path.relative_to(package_path)} test")
                break
        else:
            log.warning(f"test {path.relative_to(package_path)} not found")

    # remove unnecessary binaries
    for pattern in REMOVE_PATH:
        for path in package_path.glob(pattern):
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            log.info(f"removed {path.relative_to(package_path)}")

    # remove tk/tcl/tix
    for path in build_info.get("tcl_library_paths", []):
        path = Path(build_info.get("tcl_library_path"), path)
        full_path = build_dir / path
        if full_path.is_dir():
            shutil.rmtree(full_path)
            log.info(f"removed {full_path.relative_to(package_path)}")


def main(dst_dir: str):
    """Get changelog."""
    out_dir = Path(dst_dir).expanduser().resolve()
    out_dir.mkdir(exist_ok=True)

    with open("PYTHON_VERSION", "r", encoding="utf-8") as file:
        version = file.read().strip()

    candidates = get_best_candidates(version)
    for platform, candidate in candidates.items():
        log.info(f"Processing {platform}")
        extracted_path = download_and_extract_candidate(out_dir, platform, candidate)
        cleanup_package(extracted_path)
        comp = "xz"
        out_path = out_dir / f"cpython-{version}-{platform}-x86_64.tar.{comp}"
        start = time.time()
        with tarfile.open(out_path, f"w:{comp}", preset=9) as tar:  # type: ignore
            tar.add(extracted_path / "python", arcname="python")
        log.info(time.time() - start)
        shutil.rmtree(extracted_path)


if __name__ == "__main__":
    typer.run(main)
