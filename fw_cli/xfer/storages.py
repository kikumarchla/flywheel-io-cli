"""Storage management implementation - all heavy imports here."""

import time
from datetime import datetime

from fw_client import errors as client_errors
from fw_storage import config
from rich import print as rprint
from rich.live import Live
from rich.table import Table
from rich.text import Text

from ..exceptions import Error, Exit
from ..state import LIVE_REFRESH_INTERVAL, get_state
from ..styles import cyan, status
from ..utils import ID_RE, autopager, format_json, format_yaml


def storage_create(
    url,
    provider,
    label,
    group,
    project,
    connector,
    mode,
    scan,
    wait,
):
    """Register a storage for imports and exports."""
    # Validate arguments
    if url and provider:
        raise Error("Cannot specify both --url and --provider")
    if not (url or provider):
        raise Error("Either --url or --provider required")

    # Generate default label if not provided
    if not label:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        label = f"Created via CLI at {timestamp}"

    # Build payload
    payload = {
        "label": label,
        "refs": {
            "group": group,
            "project": project,
            "connector": connector,
        },
    }

    if url:
        # Parse and validate storage URL
        CONFIG_CLASSES = {
            "fs": config.FSConfig,
            "s3": config.S3Config,
            "gs": config.GSConfig,
            "az": config.AZConfig,
        }
        config_cls = CONFIG_CLASSES.get(url[:2])
        if not config_cls:
            raise Error(f"Unsupported storage type in URL: {url[:2]}")

        # cls.from_url handles env loading & validation
        conf = config_cls.from_url(url)
        payload["url"] = conf.full_url

        # fs:// should use an absolute path in remote/connector context
        if url.startswith("fs://") and url[5] != "/":
            raise Error("Absolute fs:// storage path required")
    else:
        payload["provider"] = provider

    # Set mode
    if provider and mode == "all":
        payload["imports_enabled"] = True
        payload["exports_enabled"] = False
    elif mode == "all":
        payload["imports_enabled"] = True
        payload["exports_enabled"] = True
    elif mode == "import":
        payload["imports_enabled"] = True
        payload["exports_enabled"] = False
    elif mode == "export":
        payload["imports_enabled"] = False
        payload["exports_enabled"] = True

    if scan is not None:
        payload["malware_scan"] = scan

    # Create the storage
    fw = get_state().fw
    storage = fw.post("/xfer/storages", json=payload)

    text = format_storage(storage)
    with Live(text, auto_refresh=False) as live:
        while wait and storage.get("status_check") not in {"success", "failed"}:
            time.sleep(LIVE_REFRESH_INTERVAL)
            storage = fw.get(f"/xfer/storages/{storage['_id']}")
            live.update(format_storage(storage), refresh=True)

    if storage.get("status_check") == "failed":
        raise Exit(code=1)
    raise Exit(code=0)


def storage_list(filters, sort, after_id, limit, output):
    """List storages."""
    fw = get_state().fw
    params = {"limit": limit}

    if filters:
        params["filter"] = ",".join(filters)
    if sort:
        params["sort"] = sort
    if after_id:
        params["after_id"] = after_id

    response = fw.get("/xfer/storages", params=params)

    if output == "text":
        rprint(format_page(response))
    elif output == "yaml":
        autopager(format_yaml(response))
    else:
        autopager(format_json(response))


def storage_get(storage_id, output):
    """Get storage by ID."""
    storage = get_storage(storage_id)

    if output == "text":
        rprint(format_storage(storage))
    elif output == "yaml":
        autopager(format_yaml(storage))
    else:
        autopager(format_json(storage))

    if storage.get("status_check") == "failed":
        raise Exit(code=1)
    raise Exit(code=0)


def storage_update(storage_id, label, config_updates, mode, scan, wait):
    """Update an existing storage by ID."""
    storage = get_storage(storage_id)
    payload = {}

    # Handle config updates
    if config_updates:
        kv_pairs = [c.split("=", maxsplit=1) for c in config_updates]
        invalid = [kv[0] for kv in kv_pairs if len(kv) == 1]
        if invalid:
            raise Error(f"Missing value for `--config`: {', '.join(invalid)}")
        nulls = ["none", "null"]
        payload["config"] = {k: None if v.lower() in nulls else v for k, v in kv_pairs}
        immutable = set(payload["config"].keys()) & {"type", "path", "bucket"}
        if immutable:
            raise Error(f"Storage {', '.join(immutable)} cannot be changed")
        payload["config"]["type"] = storage["config"]["type"]

    # Handle label update
    if label:
        payload["label"] = label

    # Handle mode update
    if mode == "all":
        payload["imports_enabled"] = True
        payload["exports_enabled"] = True
    elif mode == "import":
        payload["imports_enabled"] = True
        payload["exports_enabled"] = False
    elif mode == "export":
        payload["imports_enabled"] = False
        payload["exports_enabled"] = True

    # Handle scan setting
    if scan is not None:
        payload["malware_scan"] = scan

    # Update the storage
    fw = get_state().fw
    storage = fw.patch(f"/xfer/storages/{storage_id}", json=payload)

    text = format_storage(storage)
    with Live(text, auto_refresh=False) as live:
        while wait and storage.get("status_check") not in {"success", "failed"}:
            time.sleep(LIVE_REFRESH_INTERVAL)
            storage = fw.get(f"/xfer/storages/{storage['_id']}")
            live.update(format_storage(storage), refresh=True)

    if storage.get("status_check") == "failed":
        raise Exit(code=1)
    raise Exit(code=0)


def storage_delete(storage_id):
    """Delete a storage by ID."""
    try:
        get_state().fw.delete(f"/xfer/storages/{storage_id}")
    except client_errors.NotFound:
        raise Error("Storage not found") from None
    rprint("Storage deleted")


# Helper functions


def get_storage(storage_id: str, **params):
    """Get a storage by ID."""
    if not ID_RE.match(storage_id):
        raise Error(f"Invalid storage id: {storage_id}")
    try:
        return get_state().fw.get(f"/xfer/storages/{storage_id}", params=params)
    except client_errors.NotFound as exc:
        raise Error(exc.json()["message"]) from None


def format_storage(storage: dict):
    """Format single storage as text."""
    table = Table(show_header=False, box=None, padding=(0, 1, 0, 0))
    table.add_column(style="bold", justify="right")
    table.add_row("ID", cyan(storage["_id"]))
    table.add_row("URL", storage["url"])
    table.add_row("Label", storage["label"])
    if storage.get("provider"):
        table.add_row("Reference", "True")
    table.add_row("Check", status(storage["status_check"]))
    if storage.get("status_check_reason"):
        table.add_row("Reason", storage["status_check_reason"])
    if storage.get("notes"):
        table.add_row("Notes", storage["notes"])
    return table


def format_page(page: dict):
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
