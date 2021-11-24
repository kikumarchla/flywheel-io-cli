"""Job Pull module."""
import logging

from fw_core_client import ClientError, ServerError
from rich import print as rprint
from typer import Argument, Exit, Option, confirm

from ...exceptions import Error
from ...state import get_state

log = logging.getLogger(__name__)


def job_retry(
    job_id: str = Argument(..., help="ID of job to retry"),
    force: bool = Option(
        False,
        "-f",
        "--force",
        help=("Force retry.  Creates a new job if the job has already been retried."),
    ),
):
    """Retry a job, creating a new job if it has already been retried."""
    state = get_state()
    try:
        j_id = state.fw.post(f"/jobs/{job_id}/retry")
        rprint(f"Job {job_id} retried with job id: {j_id.id}")
        raise Exit()
    except (ClientError, ServerError) as exc:
        if exc.status_code == 403:
            raise Error("User does not have permissions for this action.") from exc
        if exc.status_code != 409:
            raise
    msg = "Job already retried, "
    if force:
        rprint(msg + "creating a new job with identical configuration.")
        proceed = True
    else:
        proceed = confirm(msg + "create a new job with identical configuration?")
    if proceed:
        job = state.fw.get(f"/jobs/{job_id}")
        resp = state.fw.post(
            "/jobs/add",
            {
                "attempt": job.attempt + 1,
                "batch": job.batch,
                "compute_provider_id": job.compute_provider_id,
                "config": job.config.config,
                "destination": job.destination,
                "gear_id": job.gear_id,
                "inputs": job.config.inputs,
                "label": job.label,
                "origin": {"type": "user", "id": state.profile.id},
                "parents": job.parents,
                "previous_job_id": job.id,
                "tags": job.tags,
            },
        )
        rprint(f"Job successfully retried with id {resp.id}")
