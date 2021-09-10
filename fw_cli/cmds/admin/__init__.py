"""Manage site configuration and resources."""
from ... import FWTyper
from . import storage

# TODO list cmds in help on a single line
admin = FWTyper(name="admin", help=__doc__)

create = FWTyper(name="create", help="Create ...")
get = FWTyper(name="get", help="Get ...")
list_ = FWTyper(name="list", help="List ...")
update = FWTyper(name="update", help="Update ...")
delete = FWTyper(name="delete", help="Delete ...")

admin.add_command(create)
admin.add_command(get)  # TODO merge get/list
admin.add_command(list_)
admin.add_command(update, hidden=True)
admin.add_command(delete, hidden=True)

# TODO add plural and singular aliases
create.add_command(storage.create, name="storage")
get.add_command(storage.get, name="storage")
list_.add_command(storage.list_, name="storages")
