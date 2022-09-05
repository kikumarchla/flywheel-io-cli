"""Update the CLI itself."""
import subprocess

from typer import Argument

from ..exceptions import Exit


# TODO cover with tests
# TODO enable update if installed via pip
def update(
    version: str = Argument("stable", metavar="[VERSION]", help="Version to update to"),
) -> None:  # pragma: no cover
    """Update the CLI using the install script in a subprocess."""
    url = f"https://storage.googleapis.com/flywheel-dist/fw-cli/{version}/install.sh"
    raise Exit(subprocess.call(f"curl {url} | bash", shell=True))
