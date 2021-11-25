"""Arguments shared between hosted and local exports."""
import enum
import typing as t

from fw_meta.exports import LEVEL_PATH, ExportLevel, ExportRule
from pydantic import BaseModel, validator
from typer import Argument, Option
from yaml import safe_load

from ...styles import cyan


class UnzipPath(str, enum.Enum):
    """Unzip member naming strategies."""

    original = "original"
    underscore = "underscore"
    basename = "basename"


class Overwrite(str, enum.Enum):
    """Existing file overwrite strategies."""

    never = "never"
    auto = "auto"
    always = "always"


class Refs(BaseModel):
    """Export references."""

    project: str
    snapshot: t.Optional[str]
    storage: str


class ExportCreate(BaseModel):
    """Export create / POST payload schema."""

    label: str
    refs: Refs
    rules: t.List[ExportRule]
    overwrite_existing: Overwrite
    delete_extra: bool
    dry_run: bool
    limit: t.Optional[int]
    ignore_conflicts: bool

    @validator("rules", pre=True)
    @classmethod
    def validate_rules(cls, val) -> t.List[ExportRule]:
        """Load additional rules from inline YAML syntax."""
        return [safe_load(f"{{{v}}}") if isinstance(v, str) else v for v in val]


project_arg: str = Argument(
    ...,
    help="Flywheel project to export files from",
)

storage_arg: str = Argument(
    ...,
    help="Destination storage to export files to",
)

snapshot_opt: str = Option(
    None,
    metavar="ID",
    help="Use a specific snapshot instead of creating one",
)

level_opt: ExportLevel = Option(
    ExportLevel.acquisition,
    "--level",
    metavar="LVL",
    show_default=False,
    help=f"Hierarchy level to export files from  [{cyan('acquisition')}]",
)

include_opt: t.List[str] = Option(
    [],
    "-i",
    "--include",
    metavar="FILT",
    show_default=False,
    help=f"Include only files matching filter {cyan('FILT')}  [multi allowed]",
)

exclude_opt: t.List[str] = Option(
    [],
    "-e",
    "--exclude",
    metavar="FILT",
    show_default=False,
    help=f"Exclude any files matching filter {cyan('FILT')}  [multi allowed]",
)

path_opt: str = Option(
    None,
    "--path",
    metavar="TPL",
    show_default=False,
    help=f"Destination path template  [{cyan(LEVEL_PATH[ExportLevel.acquisition])}]",
)

unzip_opt: bool = Option(
    False,
    "--unzip",
    show_default=False,
    help="Unzip archives when exporting to the destination",
)

unzip_path_opt: UnzipPath = Option(
    UnzipPath.original,
    "--unzip-path",
    metavar="TYPE",
    show_default=False,
    help=f"Unzip member naming  [{cyan('original')}|underscore|basename]",
)

rules_opt: t.List[str] = Option(
    [],
    "-r",
    "--rule",
    metavar="RULE",
    show_default=False,
    help="Additional export rule  [inline YAML, multi allowed]",
)

overwrite_existing_opt: Overwrite = Option(
    Overwrite.auto,
    "--overwrite",
    metavar="WHEN",
    show_default=False,
    help=f"Overwrite existing files  [never|{cyan('auto')}|always]",
)

delete_extra_opt: bool = Option(
    False,
    "--delete-extra",
    show_default=False,
    help="Remove files that are not part of the export",
)

dry_run_opt: bool = Option(
    False,
    "--dry-run",
    show_default=False,
    help="Process files without actually transferring them",
)

limit_opt: t.Optional[int] = Option(
    None,
    "--limit",
    metavar="N",
    help=f"Process max {cyan('N')} files and skip the rest",
)
