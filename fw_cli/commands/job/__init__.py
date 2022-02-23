"""Interact with and control FW jobs."""
from ...patch import FWTyper
from .pull import job_pull
from .retry import job_retry

job = FWTyper(name="job", help=__doc__)
job.add_command(job_pull, name="pull")
job.add_command(job_retry, name="retry")
