"""Local export using the client machine."""
import typing as t

from fw_meta.exports import ExportLevel

from . import args


def local(  # pylint: disable=too-many-arguments,unused-argument
    project: str = args.project_arg,
    storage: str = args.storage_arg,
    snapshot: t.Optional[str] = args.snapshot_opt,
    level: ExportLevel = args.level_opt,
    include: t.List[str] = args.include_opt,
    exclude: t.List[str] = args.exclude_opt,
    path: str = args.path_opt,
    unzip: bool = args.unzip_opt,
    unzip_path: args.UnzipPath = args.unzip_path_opt,
    rules: t.List[str] = args.rules_opt,
    overwrite_existing: args.Overwrite = args.overwrite_existing_opt,
    delete_extra: bool = args.delete_extra_opt,
    dry_run: t.Optional[int] = args.dry_run_opt,
) -> None:
    """Export through the local machine.

    Examples:
    fw-beta export fw://group/Project s3://bucket
    """
    raise NotImplementedError  # pragma: no cover
