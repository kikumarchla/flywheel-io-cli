#!/usr/bin/env python3
"""Repack/optimize python standalone package."""

import argparse
import glob
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

import requests
import zstandard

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
REMOVE_SO = [
    "/**/_ctypes_test*.so",
    "/**/_testbuffer*.so",
    "/**/_testcapi.*.so",
    "/**/_testimportmultiple.*.so",
    "/**/_testmultiphase.*.so",
    "/**/xxlimited.*.so",
    "/**/_xxsubinterpreters.*.so",
    "/**/_xxtestfuzz.*.so",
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

    def get_candidates(resp):
        candidates = dict.fromkeys(platform_regex.keys())
        for release in resp.json():
            for asset in release.get("assets", {}):
                if not asset.get("browser_download_url") or not asset.get("name"):
                    print("#")
                    continue
                name = asset.get("name")
                # print(name)
                for platform, regex in platform_regex.items():
                    if re.match(regex, name) and not candidates[platform]:
                        candidates[platform] = {
                            "name": name,
                            "url": asset.get("browser_download_url"),
                        }
                        if None not in candidates.values():
                            return candidates
        return candidates

    with requests.Session() as sess:
        resp = sess.get(
            "https://api.github.com/repos/indygreg/python-build-standalone/releases",
            allow_redirects=True,
            timeout=10,
        )
        if not resp.ok:
            print("Response not successfull")
            sys.exit(1)
        candidates = get_candidates(resp)

    for platform, _ in platform_regex.items():
        if not candidates.get(platform, {}).get("url"):
            print(f"Could not get candidate for {platform}")
            sys.exit(1)
    return candidates


def download_and_extract_candidate(out_dir, platform, candidate):
    """Download and extract package."""
    out_file_path = os.path.join(out_dir, candidate.get("name"))
    extracted_path = os.path.join(out_dir, "extracted_" + platform)

    response = requests.get(candidate.get("url"), stream=True)
    with open(out_file_path, "wb") as out_file:
        for chunk in response.iter_content(chunk_size=1024):
            out_file.write(chunk)

    if out_file_path.endswith("tar.zst"):
        extract_zst(out_file_path, extracted_path)
    else:
        print("Not tar.zst file")
        sys.exit(1)

    os.remove(out_file_path)
    return extracted_path


def extract_zst(archive, out_path):
    """Extract zstandard package."""
    if zstandard is None:
        raise ImportError("pip install zstandard")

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
    for file in glob.glob(package_path + "/**/PYTHON.json", recursive=True):
        build_dir = os.path.dirname(file)
        with open(file, "r", encoding="utf-8") as fp:
            build_info = json.load(fp)
        break

    if not build_info or not build_dir:
        print("Could nor find/parse PYTHON.json")
        sys.exit(1)

    # remove extensions
    for extension in REMOVE_EXTENSION:
        details = build_info.get("build_info", {}).get("extensions", {}).get(extension)
        if not details:
            print(f"extension '{extension}' not found")
            continue

        for detail in details:
            for obj in detail.get("objs", []):
                os.remove(os.path.join(build_dir, obj))

            for obj in detail.get("license_paths", []):
                os.remove(os.path.join(build_dir, obj))
        print(f"removed '{extension}' extension")

    # remove modules
    module_paths = [
        os.path.join(build_dir, build_info.get("python_paths", {}).get("stdlib")),
        os.path.join(build_dir, build_info.get("python_paths", {}).get("purelib")),
        os.path.join(build_dir, build_info.get("python_paths", {}).get("platlib")),
    ]

    for module in REMOVE_MODULES:
        found = False
        for m_dir in module_paths:
            path = os.path.join(m_dir, module)
            if os.path.isdir(path):
                shutil.rmtree(path)
                found = True
                break
        if not found:
            print(f"module '{module}' not found")
        else:
            print(f"removed '{module}' module")

    # remove test packages
    tests = build_info.get("python_stdlib_test_packages", [])
    for test in tests:
        t_dir = re.sub(r"\.", re.escape(os.path.sep), test)
        found = False
        for m_dir in module_paths:
            path = os.path.join(m_dir, t_dir)
            if os.path.isdir(path):
                shutil.rmtree(path)
                found = True
                break
        if not found:
            print(f"test '{test}' not found")
        else:
            print(f"removed '{test}' test")

    # remove so
    for pattern in REMOVE_SO:
        for file in glob.glob(package_path + pattern, recursive=True):
            os.remove(file)
            print(f"removed {os.path.basename(file)}")

    # remove tk/tcl/tix
    for path in build_info.get("tcl_library_paths", []):
        full_path = os.path.join(build_dir, build_info.get("tcl_library_path"), path)
        if os.path.exists(full_path):
            shutil.rmtree(full_path)
            print(f"removed '{os.path.join(build_info.get('tcl_library_path'), path)}'")


def main(args=None):
    """Get changelog."""
    parser = argparse.ArgumentParser(
        description="Download and optimize standalone python packages"
    )
    parser.add_argument(
        "out_dir",
        metavar="DIR",
        type=str,
        help="Directory to store the packages",
    )

    args = parser.parse_args(args)

    out_dir = Path(args.out_dir).expanduser().resolve()
    os.makedirs(out_dir, exist_ok=True)

    with open("PYTHON_VERSION", "r", encoding="utf-8") as file:
        version = file.read().strip()

    candidates = get_best_candidates(version)
    for platform, candidate in candidates.items():
        print(f"Processing {platform}")
        extracted_path = download_and_extract_candidate(out_dir, platform, candidate)
        cleanup_package(extracted_path)
        out_path = os.path.join(out_dir, f"cpython-{version}-{platform}-x86_64.tar.gz")
        with tarfile.open(out_path, "w:gz") as tar:
            tar.add(os.path.join(extracted_path, "python"), arcname="python")
        shutil.rmtree(extracted_path)


if __name__ == "__main__":  # pragma: no cover
    main()
