"""Storage related commands."""
import typing as t
from datetime import datetime
from functools import partial
from shutil import get_terminal_size

from fw_core_client import ClientError
from tabulate import tabulate
from typer import Argument, Option, echo, echo_via_pager, style
from typer.colors import CYAN

from ...core import ID_RE
from ...state import get_state
from ...utils import Error, truncate


def create(
    url: str = Argument(..., help="Storage url"),
    label: t.Optional[str] = Option(None, help="Storage label"),
    connector: t.Optional[str] = Option(
        None, help="Connector to use for hosted exports"
    ),
    group: t.Optional[str] = Option(None, help="Group to link the storage to"),
    project: t.Optional[str] = Option(None, help="Project to link the storage to"),
) -> None:
    """Create storage for hosted exports."""
    if not label:
        label = f"Storage by CLI {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
    payload: dict = {"label": label, "url": url}
    if group or project or connector:
        payload.setdefault("refs", {})
    if group:
        payload["refs"]["group"] = group
    if project:
        payload["refs"]["project"] = project
    if connector:
        payload["refs"]["connector"] = connector
    # TODO error handling
    storage = get_state().fw.post("/xfer/storages", json=payload)
    echo(format_table([storage]))


def get(
    storage: str = Argument(
        ...,
        help="ID of the storage to get detail about",
    ),
) -> None:
    """Get storage."""
    if not ID_RE.match(storage):
        raise Error("Invalid storage id")

    try:
        storage = get_state().fw.get(f"/xfer/storages/{storage}")
    except ClientError as exc:
        if exc.status_code == 404:
            raise Error("Storage not found") from None
        raise
    echo(format_table([storage]))


STYLES: dict[str, t.Callable] = dict(
    header=partial(style, underline=True),
    id=partial(style, fg=CYAN),
)


def list_() -> None:
    """List storages."""
    # TODO support pagination
    storages = get_state().fw.get("/xfer/storages").results
    if not storages:
        echo("Nothing to show")
    else:
        term_height = get_terminal_size()[1]
        use_pager = len(storages) > term_height - 1
        echo_fn = echo_via_pager if use_pager else echo
        echo_fn(format_table(storages))  # type: ignore


def format_table(storages) -> str:
    """Return a list of storages formatted as a table."""
    headers = ["ID", "Url", "Label"]
    return tabulate(
        (format_row(st) for st in storages),
        headers=[STYLES["header"](header) for header in headers],
        tablefmt="plain",
        colalign=["left"],
    )


def format_row(storage) -> list[str]:
    """Return the formatted columns for a storage."""
    return [
        STYLES["id"](storage._id),  # pylint: disable=protected-access
        f"{truncate(storage.url, 35):>35}",
        storage.label,
    ]
