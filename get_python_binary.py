#!/usr/bin/env python3

import json
import os
import re
import sys
import tarfile
import tempfile

import requests


def get_best_candidates(version, platforms=["windows", "darwin", "linux"]):
    # groups: worst to best order!
    priority = {
        "windows": {
            "regex": "cpython-"
            + re.escape(version)
            + r"-x86_64-pc-windows-msvc-([^-]+)-([^-]+)-[0-9T]+\..*",
            "groups": [
                [
                    "static",
                    "shared",
                ],
                [
                    "noopt" "lto",
                    "pgo",
                    "pgo+lto",
                ],
            ],
        },
        "darwin": {
            "regex": "cpython-"
            + re.escape(version)
            + r"-x86_64-apple-darwin-([^-]+)-[0-9T]+\..*",
            "groups": [
                [
                    "noopt" "lto",
                    "pgo",
                    "pgo+lto",
                ]
            ],
        },
        "linux": {
            "regex": "cpython-"
            + re.escape(version)
            + r"-x86_64-unknown-linux-([^-]+)-([^-]+)-[0-9T]+\..*",
            "groups": [
                [
                    "gnu",
                ],
                [
                    "noopt" "lto",
                    "pgo",
                    "pgo+lto",
                ],
            ],
        },
    }

    def get_candidate_score(name):
        for platform, settings in priority.items():
            match = re.match(settings["regex"], name)
            if match:
                value = 0
                for i in range(len(settings["groups"])):
                    try:
                        index = settings["groups"][i].index(match.groups()[i])
                        value += pow(10, i) + index
                    except ValueError:
                        return None, 0
                return platform, value
        return None, 0

    candidates = {}

    with requests.Session() as sess:
        resp = sess.get(
            "https://api.github.com/repos/indygreg/python-build-standalone/releases",
            allow_redirects=True,
            timeout=10,
        )
        if not resp.ok:
            print("Response not successfull")
            sys.exit(1)
        for release in resp.json():
            for asset in release.get("assets", {}):
                if not asset.get("url") or not asset.get("name"):
                    continue
                name = asset.get("name")
                platform, score = get_candidate_score(name)
                if score:
                    candidates.setdefault(
                        platform, {"url": None, "name": None, "score": 0, "size": 0}
                    )
                    if candidates[platform]["score"] < score:
                        candidates[platform]["score"] = score
                        candidates[platform]["url"] = asset.get("browser_download_url")
                        candidates[platform]["name"] = asset.get("name")
                        candidates[platform]["size"] = asset.get("size")

    for platform in platforms:
        if not candidates.get(platform, {}).get("url"):
            print(f"Could not get candidate for {platform}")
            sys.exit(1)

    return {k: candidates[k] for k in platforms}


def download_and_extract_candidate(out_dir, url, name):
    out_file_path = os.path.join(out_dir, name)
    with requests.Session() as sess:
        response = sess.get(url, stream=True)
        out_file = open(out_file_path, "wb")
        for chunk in response.iter_content(chunk_size=1024):
            out_file.write(chunk)

    tar = tarfile.open(out_file_path)
    tar.extractall()
    tar.close()


if __name__ == "__main__":  # pragma: no cover
    with open("PYTHON_VERSION") as fp:
        version = fp.read().strip()

    candidates = get_best_candidates(version)
    print(candidates)

    tmp_dir = tempfile.TemporaryDirectory()

    # name="cpython-3.8.6-x86_64-unknown-linux-gnu-pgo-20201003T2016.tar.zst"

    # version = "3.8.6"
    # regex = "cpython-" + re.escape(version) + r"-x86_64-unknown-linux-gnu-([^-]+)-[0-9T]+\..*"
    # match = re.match(regex, name)
    # print(match.groups())
