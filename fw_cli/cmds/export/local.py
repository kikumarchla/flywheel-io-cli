"""Local export using the client machine."""
import typing as t

from . import base


def local(  # pylint: disable=too-many-arguments,unused-argument
    project: str = base.project_arg,
    storage: str = base.storage_arg,
    snapshot: t.Optional[str] = base.snapshot_opt,
    level: base.Level = base.level_opt,
    include: t.List[str] = base.include_opt,
    exclude: t.List[str] = base.exclude_opt,
    template_path: str = base.template_path_opt,
    unzip: bool = base.unzip_opt,
    unzip_path: base.UnzipPath = base.unzip_path_opt,
    templates: t.List[str] = base.templates_opt,
    overwrite_existing: base.Overwrite = base.overwrite_existing_opt,
    delete_extra: bool = base.delete_extra_opt,
    dry_run: t.Optional[int] = base.dry_run_opt,
) -> None:
    """Export through the local machine.

    Examples:
    fw export fw://group/Project s3://bucket
    """
    raise NotImplementedError  # pragma: no cover
