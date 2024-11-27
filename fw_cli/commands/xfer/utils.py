"""Common xfer related utils."""

FINALS = {"success", "completed", "skipped", "failed", "canceled", "cancelled"}
COMPAT = {"canceling": "cancelling", "canceled": "cancelled"}


def get_status(op_or_progress: dict) -> str:
    """Return operation status."""
    status = op_or_progress.get("status2", op_or_progress.get("status")) or ""
    return COMPAT.get(status, status)


def has_failed(op_or_progress: dict) -> bool:
    """Return True if the operation has failed files."""
    return op_or_progress.get("totals", {}).get("failed_files", 0) > 0
