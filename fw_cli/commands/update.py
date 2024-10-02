"""Update the CLI."""

import os
import subprocess
import sysconfig
import tempfile

import requests
from rich import print as rprint
from typer import Argument

from ..exceptions import Error, Exit

FW_DIST = "https://storage.googleapis.com/flywheel-dist"


def update(
    version: str = Argument("stable", metavar="[VERSION]", help="Version to update to"),
) -> None:  # pragma: no cover
    """Update the CLI.

    Use the VERSION argument to update to a specific version:

    - latest - the latest dev build (only available if installed via script)
    - stable - the latest tagged version (default)
    - <tag>  - previously tagged version
    """
    # validate the specified version
    platform, arch = sysconfig.get_platform().split("-")
    if platform == "win":
        installer = f"{FW_DIST}/fw-cli/{version}/install.ps1"
    else:
        installer = f"{FW_DIST}/fw-cli/{version}/install.sh"
    response = requests.head(installer, timeout=(5, 10))
    if response.status_code in (403, 404):
        raise Error(f"Could not find the specified version: {version})")

    # detect the original installation method and use the same to update
    if os.getenv("FW_CLI_INSTALL_DIR"):
        # installed via the recommended script which sets the install dir
        rprint(f"Updating CLI to {version} using installer")
        if platform == "win":
            with tempfile.TemporaryDirectory() as tmpdir:
                process_webreq = subprocess.Popen(
                    [
                        "Invoke-WebRequest",
                        installer,
                        "-OutFile",
                        tmpdir + "/install.ps1",
                    ]
                )
                process_webreq.wait()
                process_install = subprocess.Popen(
                    ["powershell", "-File", tmpdir + "/install.ps1"]
                )
                process_install.communicate()
                return Exit(process_install.returncode)
        else:
            curl, bash = ["curl", installer], ["bash"]
            process_curl = subprocess.Popen(curl, stdout=subprocess.PIPE)
            process_wc = subprocess.Popen(bash, stdin=process_curl.stdout)
            process_curl.stdout.close()
            process_wc.communicate()
            return Exit(process_wc.returncode)

    # TODO consistently rename and enable pypi publishing (git=pypi=docker=fw-cli)
    # TODO uncomment this section when pypi publishing is enabled
    # if "/site-packages/" in __file__:
    #     # installed via pip from pypi
    #     rprint(f"Updating CLI to {version} using pip")
    #     if version == "stable":
    #         spec = ""
    #     elif re.match(r"\d+\.\d+\.\d+", version):
    #         spec = f"=={version}"
    #     else:
    #         raise Error(f"Only SemVer versions supported via pip (got {version})")
    #     raise Exit(subprocess.call(f"pip install --update fw-cli{spec}"))

    # installed from source (either from git+https:// or a local clone)
    raise Error("Cannot update CLI because it wasn't installed via install.sh")
