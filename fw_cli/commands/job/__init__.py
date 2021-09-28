"""Interact with and control FW jobs."""
from ...patch import FWTyper
from .pull import pull

job = FWTyper(name="job", help=__doc__)
job.add_command(pull, name="pull")
