"""Xfer storage CRUD commands."""
import re
import time
import typing as t
from datetime import datetime
from pathlib import Path

from fw_core_client import errors as client_errors
from rich import print as rprint
from rich.live import Live
from rich.table import Table
from rich.text import Text
from typer import Argument, Option

from ...exceptions import Error
from ...state import get_state
from ...styles import cyan, status
from ..utils import OutputFormat, autopager, format_json, format_yaml, output_arg


def create(  # pylint: disable=too-many-arguments, too-many-locals
    url: str = Argument(
        ...,
        help="Storage connection URL",
    ),
    label: t.Optional[str] = Option(
        None,
        metavar="TXT",
        help=r"Label to assign to the storage  \[default: generated]",
    ),
    group: t.Optional[str] = Option(
        None,
        metavar="GRP",
        help="Group to bind storage use and permissions to",
    ),
    project: t.Optional[str] = Option(
        None,
        metavar="PRJ",
        help="Project to bind storage use and permissions to",
    ),
    connector: t.Optional[str] = Option(
        None,
        metavar="ID",
        hidden=True,
        help="Connector to attach the storage to",
    ),
    wait: bool = Option(
        False,
        "--wait",
        help="Wait for the status check to finish before exit",
    ),
) -> None:
    r"""Register a storage for hosted imports and exports.

    Examples:
    fw-beta admin storage create "s3://bucket?access_key_id=...&secret_access_key=..."
    fw-beta admin storage create "gs://bucket/prefix?service_account_key=~/key.json"

    URLs:
    _Type_  _Format_                         _Params_
    Amazon  s3://bucket\[/prefix]             access_key_id, secret_access_key
    Google  gs://bucket\[/prefix]             service_account_key
    Azure   az://account/container\[/prefix]  access_key
    Local   fs:///path                       uid, gid

    Credentials can be provided explicitly as part of the URL or implicitly
    by configuring the connector to have read/write access to the storage.
    """
    if not label:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        label = f"Created via CLI at {timestamp}"

    payload = {
        "url": url,
        "label": label,
        "refs": {
            "group": group,
            "project": project,
            "connector": connector,
        },
    }

    match = re.match(r"gs://.*\?.*(service_account_key=([^&]+))", url)
    if match:
        path = Path(match.groups()[1]).expanduser().resolve()
        value = path.read_text(encoding="utf8") if path.exists() else match.groups()[1]
        payload["url"] = url.replace(match.groups()[0], "").rstrip("? ")
        payload["env"] = {"GS_SERVICE_ACCOUNT_KEY": value}

    fw = get_state().fw
    storage = fw.post("/xfer/storages", json=payload)
    text = format_storage(storage)
    with Live(text, auto_refresh=False) as live:
        status_check = storage.status_check
        while wait and not status_check in {"success", "failed"}:  # pragma: no cover
            time.sleep(1)
            storage = fw.get(f"/xfer/storages/{storage['_id']}")
            live.update(format_storage(storage), refresh=True)


def list_(
    filters: t.Optional[list[str]] = Option(
        None,
        "--filter",
        metavar="EXPR",
        help="Filter storages using expressions",
    ),
    sort: t.Optional[str] = Option(
        None,
        metavar="FIELD",
        help="Sort results by the given field[:order]",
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
    """List storages.

    Examples:
    fw-beta admin storages list --filter status_check=success
    """
    fw = get_state().fw
    params: dict = {"limit": limit}
    if filters:
        params["filter"] = ",".join(filters)
    if sort:
        params["sort"] = sort
    if after_id:
        params["after_id"] = after_id
    response = fw.get("/xfer/storages", params=params)
    if output == OutputFormat.text:
        rprint(format_page(response))
    elif output == OutputFormat.yaml:
        autopager(format_yaml(response))
    else:
        autopager(format_json(response))


def get(
    storage_id: t.Optional[str] = Argument(
        None,
        metavar="[STORAGE]",
        help="Storage ID to show the details for",
    ),
    output: OutputFormat = output_arg,
) -> None:
    """Get storage by ID.

    Examples:
    fw-beta admin storage get <STORAGE>
    """
    fw = get_state().fw
    try:
        storage = fw.get(f"/xfer/storages/{storage_id}")
    except client_errors.NotFound:
        raise Error("Storage not found") from None
    if output == OutputFormat.text:
        rprint(format_storage(storage))
    elif output == OutputFormat.yaml:
        autopager(format_yaml(storage))
    else:
        autopager(format_json(storage))


def delete(
    storage_id: str = Argument(
        ...,
        metavar="STORAGE",
        help="Storage ID to delete",
    ),
) -> None:
    """Delete a storage by ID."""
    try:
        get_state().fw.delete(f"/xfer/storages/{storage_id}")
    except client_errors.NotFound:
        raise Error("Storage not found") from None
    rprint("Storage deleted")


def format_storage(storage: dict) -> Table:
    """Format single storage as text."""
    table = Table(show_header=False, box=None, padding=(0, 1, 0, 0))
    table.add_column(style="bold", justify="right")
    table.add_row("ID", cyan(storage["_id"]))
    table.add_row("URL", storage["url"])
    table.add_row("Label", storage["label"])
    table.add_row("Check", status(storage["status_check"]))
    if storage.get("status_check_reason"):
        table.add_row("Reason", storage["status_check_reason"])
    if storage.get("notes"):
        table.add_row("Notes", storage["notes"])
    return table


def format_page(page: dict) -> t.Union[Text, Table]:
    """Format storages page as text."""
    if not page["results"]:
        return Text("Nothing to show")
    header = ["ID", "Type", "Check", "Label"]
    table = Table(*header, box=None, padding=(0, 1, 0, 0))
    for storage in page["results"]:
        table.add_row(
            cyan(storage["_id"]),
            storage["config"]["type"],
            status(storage["status_check"]),
            storage["label"],
        )
    return table
