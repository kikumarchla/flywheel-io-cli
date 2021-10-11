"""Xfer storage CRUD commands."""
import re
import time
import typing as t
from collections import defaultdict
from datetime import datetime
from functools import partial
from pathlib import Path

from fw_core_client import ClientError
from rich.live import Live
from rich.text import Text
from tabulate import tabulate
from typer import Argument, Option, echo, style
from typer.colors import CYAN

from ...exceptions import Error
from ...state import get_state
from ..utils import ID_RE, autopager


def create(  # pylint: disable=too-many-arguments
    url: str = Argument(
        ...,
        help="Storage connection URL",
    ),
    label: t.Optional[str] = Option(
        None,
        metavar="TXT",
        help="Label to assign to the storage  [default: generated]",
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
    """Register a storage for hosted exports.

    Examples:
    fw-beta admin create storage "s3://bucket?access_key_id=...&secret_access_key=..."
    fw-beta admin create storage "gs://bucket/prefix?service_account_key=~/key.json"

    URLs:
    _Type_  _Format_                         _Params_
    Amazon  s3://bucket[/prefix]             access_key_id, secret_access_key
    Google  gs://bucket[/prefix]             service_account_key
    Azure   az://account/container[/prefix]  access_key
    Local   fs:///path                       uid, gid

    Credentials can be provided explicitly as part of the URL or implicitly
    by configuring the connector to have read/write access to the storage.
    """
    if not label:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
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

    # TODO error handling
    storage = get_state().fw.post("/xfer/storages", json=payload)
    # TODO display storage note
    # TODO unify styling to only use rich / console markup
    # https://rich.readthedocs.io/en/latest/markup.html#syntax
    if not wait:
        echo(format_table([storage]))
    # TODO merge wait / no-wait code-paths after style unification
    else:  # pragma: no cover
        text = Text(format_table([storage]))
        with Live(text, auto_refresh=False) as live:
            while wait and storage.status_check not in {"success", "failed"}:
                time.sleep(1)
                storage = get_state().fw.get(f"/xfer/storages/{storage['_id']}")
                live.update(Text(format_table([storage])), refresh=True)


def get(
    storage: t.Optional[str] = Argument(
        None,
        help="Storage ID to show the details for",
    ),
    # TODO add filter options [status + TBD]
) -> None:
    """Get a storage by ID or list multiple storages.

    Examples:
    fw-beta admin get storage <STORAGE>
    fw-beta admin get storages
    """
    if storage:
        if not ID_RE.match(storage):
            raise Error("Invalid storage id")
        try:
            storage = get_state().fw.get(f"/xfer/storages/{storage}")
        except ClientError as exc:
            if exc.status_code == 404:
                raise Error("Storage not found") from None
            raise
        echo(format_table([storage]))
    else:
        # TODO support pagination
        response = get_state().fw.get("/xfer/storages")
        if not response.total:
            echo("Nothing to show")
        else:
            autopager(paginate_storages(response))


def paginate_storages(response) -> t.Generator[str, None, None]:
    """Storage paginator."""
    header_shown = False
    while response.count:
        table = format_table(response.results)
        lines = table.splitlines()
        # TODO refactor without header flag + rich text
        for line in lines[1 if header_shown else 0 :]:
            header_shown = True
            yield f"{line}\n"
        response = get_state().fw.get(
            "/xfer/storages", params={"after_id": response.next_after_id}
        )


# TODO unify styling and coloring (especially statuses)
# TODO row formatting should be simply f-string-based (only last col not fixed)
STATUS_CLR = dict(success="green", failed="red")
STYLES: dict[str, t.Callable] = defaultdict(
    header=partial(style, underline=True),
    id=partial(style, fg=CYAN),
)


def format_table(storages) -> str:
    """Return a list of storages formatted as a table."""
    headers = ["ID", "Type", "Check", "Label"]
    return tabulate(
        (format_row(st) for st in storages),
        headers=[STYLES["header"](header) for header in headers],
        tablefmt="plain",
        colalign=["left"],
    )


def format_row(storage) -> list[str]:
    """Return the formatted columns for a storage."""
    status = storage.status_check
    return [
        STYLES["id"](storage._id),  # pylint: disable=protected-access
        storage.config.type,
        style(status, fg=STATUS_CLR.get(status, "blue")),
        storage.label,
    ]
