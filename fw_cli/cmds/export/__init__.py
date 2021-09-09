"""Export data from FW to a storage."""
from ... import FWTyper
from .hosted import hosted
from .local import local

export = FWTyper(name="export", help=__doc__)
export.add_command(hosted)
export.add_command(local, hidden=True)
