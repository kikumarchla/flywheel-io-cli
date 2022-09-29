"""Export data from FW to a storage."""
from ...patch import FWTyper
from .hosted import hosted
from .local import local

# TODO refactor export module according to import design:
# * remove hosted subcommand: fw export run (eventually add --local)
# * make --project and --storage required optargs
# * --show -> fw export get
# * --list -> fw export list (TODO reconsider using list in gears/jobs)
# * --logs -> fw export logs
# * --cancel -> fw export cancel
export = FWTyper(name="export", help=__doc__)
export.add_command(hosted)
export.add_command(local, hidden=True)
