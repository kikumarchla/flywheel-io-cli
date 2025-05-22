"""Interact with and control FW batch jobs."""

from ....patch import FWTyper
from . import batch_run

batch = FWTyper(name="batch", help=__doc__)
batch.add_command(batch_run.batch_run, name="run")
