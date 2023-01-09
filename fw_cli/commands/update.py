"""Update the CLI."""
import os
import re
import subprocess

import requests
from rich import print as rprint
from typer import Argument

from ..exceptions import Error, Exit

FW_DIST = "https://storage.googleapis.com/flywheel-dist"


def update(
    version: str = Argument("stable", metavar="[VERSION]", help="Version to update to"),
) -> None:  # pragma: no cover
    """Update the CLI to the last tagged, stable version.

    Use the VERSION argument to update to a specific version instead of stable.

    - latest   - the bleeding-edge build from the tip of the main branch
    - <branch> - branch-specific builds for feature testing
    - <tag>    - tag builds for explicitly using a specific version
    """
    install_sh = f"{FW_DIST}/fw-cli/{version}/install.sh"
    response = requests.head(install_sh, timeout=(5, 10))
    if response.status_code in (403, 404):
        raise Error(f"Could not find the specified version (got {version})")
    # detect the original installation method and use the same to update
    if os.getenv("FW_CLI_INSTALL_DIR"):
        # installed via the recommended script which sets the install dir
        rprint(f"Updating CLI to {version} using install.sh")
        raise Exit(subprocess.call(f"curl {install_sh} | bash", shell=True))
    # TODO consistently rename and enable pypi publishing (git=pypi=docker=fw-cli)
    if "/site-packages/" in __file__:
        # installed via pip from pypi
        rprint(f"Updating CLI to {version} using pip")
        if version == "stable":
            spec = ""
        elif re.match(r"\d+\.\d+\.\d+", version):
            spec = f"=={version}"
        else:
            raise Error(f"Only SemVer versions supported via pip (got {version})")
        raise Exit(subprocess.call(f"pip install --update fw-cli{spec}"))
    # installed via poetry from a local git clone
    raise Error("Cannot update local poetry install")
