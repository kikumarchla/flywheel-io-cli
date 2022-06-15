"""Smart copy."""
from ...patch import FWGroup, FWTyper
from . import (
    common,
    create,
)

smart_copy = FWTyper(
    name="smart-copy",
    cls=FWGroup,
    callback=common.flag_commands,
    help=__doc__,
    invoke_without_command=True,
)
smart_copy.add_command(create.smart_copy, name='create')
