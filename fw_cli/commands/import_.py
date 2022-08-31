"""Import data from a storage to FW."""
# pylint: disable=unused-argument
import typing as t

from typer import Argument, Option

from ..patch import FWTyper
from .utils import OutputFormat, output_arg

project_arg: str = Option(
    ...,
    "-p",
    "--project",
    metavar="PRJ",
    help="Flywheel project to import files to",
)

storage_arg: str = Option(
    ...,
    "-s",
    "--storage",
    metavar="ID",
    help="Storage to import files from",
)

wait_arg = Option(
    False,
    "--wait",
    is_eager=True,
    help="Wait for the import to finish before exit",
)


def run(
    project: str = project_arg,
    storage: str = storage_arg,
    wait: bool = wait_arg,
) -> None:
    """Import data from a storage to a project via the connector service.

    Example:
    fw-beta import run --project fw://group/Project --storage <ID>
    """


def get(
    import_id: str = Argument(
        ...,
        metavar="IMPORT",
        help="Import ID to show the details for",
    ),
    wait: bool = wait_arg,
    output: OutputFormat = output_arg,
) -> None:
    """Get import by ID.

    Examples:
    fw-beta import get <IMPORT>
    """


def list_(
    filters: t.Optional[list[str]] = Option(
        None,
        "--filter",
        metavar="EXPR",
        help="Filter imports using expressions",
    ),
    after_id: t.Optional[str] = Option(
        None,
        metavar="ID",
        help="Page token to show results after",
    ),
    limit: int = Option(
        25,
        metavar="INT",
        help=r"Page limit  \[default: 25]",
    ),
    output: OutputFormat = output_arg,
) -> None:
    """List imports.

    Examples:
    fw-beta imports list --filter status=running
    """


def cancel(
    import_id: str = Argument(
        ...,
        metavar="IMPORT",
        help="Import ID to cancel",
    ),
    wait: bool = wait_arg,
) -> None:
    """Cancel an import by ID.

    Examples:
    fw-beta import cancel <ID>
    """


import_ = FWTyper(name="import", help=__doc__)
import_.add_command(run)
import_.add_command(get)
import_.add_command(list_, name="list")
import_.add_command(cancel)
