"""Gear permission module."""
import logging
import re
import typing as t

from fw_core_client import ClientError, CoreClient, ServerError
from pydantic import BaseModel
from rich import box
from rich import print as rprint
from rich.table import Table
from typer import Argument, Option

from ...exceptions import Error
from ...state import get_state
from ...styles import green
from ..utils import autopager

log = logging.getLogger(__name__)

PERMISSION_TYPES = ["groups", "projects", "users"]


class GearPermissions(BaseModel):
    """Gear permissions model."""

    groups: t.List[str] = []
    projects: t.List[str] = []
    users: t.List[str] = []


def permission(  # pylint: disable=too-many-arguments,too-many-locals
    gear_name: str = Argument(..., help="Gear name", show_default=False),
    add: bool = Option(False, "-a", "--add", help="Add the provided permissions"),
    delete: bool = Option(
        False, "-d", "--delete", help="Delete the provided permissions"
    ),
    group: t.List[str] = Option(
        [], "-g", "--group", help="Group ID(s) to add or remove"
    ),
    project: t.List[str] = Option(
        [], "-p", "--project", help="Project ID(s) to add or remove"
    ),
    user: t.List[str] = Option([], "-u", "--user", help="User ID(s) to add or remove"),
):
    """Show or modify gear permissions."""
    state = get_state()
    version = state.fw.get("/api/version")
    if "fix_add_gear_series_for_all_gears" not in version.applied_fixes:
        raise Error(
            "Gear permissions not supported on Flywheel version "
            f"{version.flywheel_release}"
        )
    if not (add or delete):
        # Show permissions
        series = state.fw.get(f"/api/gears/{gear_name}/series")
        permissions = GearPermissions(**(series.permissions or {}))
        render_gear_permissions(series.name, permissions, state.fw)
        return
    if add and delete:
        raise Error("Only one of add or delete may be used")
    rprint(f"Changing {gear_name} permissions")
    series = state.fw.get(f"/api/gears/{gear_name}/series")
    permissions = GearPermissions(**(series.permissions or {}))
    for key, val in [("groups", group), ("projects", project), ("users", user)]:
        for el in val:
            perm = getattr(permissions, key)
            el = parse_input(key, el, state.fw)
            if add:
                if el not in perm:
                    perm.append(el)
            else:
                if el in perm:
                    perm.remove(el)
    try:
        payload = permissions.dict()
        res = state.fw.put(f"/api/gears/{gear_name}/permissions", json=payload)
        out = GearPermissions(**(res.permissions or {}))
        rprint(green("Success! Result: "))
        render_gear_permissions(res.name, out, state.fw)
    except (ClientError, ServerError) as e:
        raise Error(f"Could not update gear permissions: {repr(e)}") from e


def parse_input(type_: str, val: str, fw: CoreClient) -> str:
    """Parse a given permission input."""
    if type_ != "projects" or re.match(r"^[0-9a-fA-F]{24}$", val):
        return val
    rprint(f"Project '{val}' not an ID, attempting to look up")
    path_list = val.replace("fw://", "").split("/")
    try:
        resp = fw.post("/api/resolve", json={"path": path_list})
        if resp and len(resp.get("path", [])) > 0:
            return resp.get("path", [])[-1].get("_id")
        raise Error(f"No project returned for path '{val}'")
    except (ClientError, ServerError) as e:
        if e.response.status_code == 404:
            raise Error(
                f"Could not find project with path '{val}'. "
                "Are you sure it exists and you have access?"
            ) from e
        raise Error(f"Error looking up project: {repr(e)}") from e


def render_gear_permissions(name: str, perms: GearPermissions, fw: CoreClient) -> None:
    """Render a gear series."""
    main_table = Table(title=f"{name} can run for: ", box=box.SIMPLE)
    # Create a column and sub-table for each permission type
    for perm in PERMISSION_TYPES:
        main_table.add_column(perm.capitalize())
    tables = {key: Table(box=None) for key in PERMISSION_TYPES}
    for table in tables.keys():
        tables[table].add_column("ID")
    tables["projects"].add_column("Label")

    # Default don't render if no permissions are set
    render = False
    # Add row to sub-tables for each entry in each permission type
    for type_ in PERMISSION_TYPES:
        for el in getattr(perms, type_):
            if type_ == "projects":
                proj = fw.get(f"/api/projects/{el}")
                el = [
                    proj._id,  # pylint: disable=protected-access
                    f"{proj.parents.group}/{proj.label}",
                ]
                tables[type_].add_row(*el)
            else:
                tables[type_].add_row(el)
            if not render:
                render = True

    if render:
        main_table.add_row(*tables.values())
        autopager(main_table)
    else:
        rprint(f"No permissions set on gear '{name}'")
