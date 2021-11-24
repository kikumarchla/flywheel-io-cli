"""Manage site configuration and resources."""
from ...patch import FWTyper
from . import storage

admin = FWTyper(name="admin", help=__doc__)

create = FWTyper(name="create", help="Add a new resource")
get = FWTyper(name="get", help="Show one or more resources")
update = FWTyper(name="update", help="Change an existing resource")
delete = FWTyper(name="delete", help="Remove an existing resource")

admin_ctx = dict(obj={"help_repl": {"COMMAND": "RESOURCE"}})
admin.add_command(create, context_settings=admin_ctx)
admin.add_command(get, context_settings=admin_ctx)
admin.add_command(update, context_settings=admin_ctx, hidden=True)
admin.add_command(delete, context_settings=admin_ctx, hidden=True)

# fw admin create
create.add_command(storage.create, name="storage")

# fw admin get
get.add_command(storage.get, name="storage")
get.add_command(storage.get, name="storages", hidden=True)

# fw admin delete
delete.add_command(storage.delete, name="storage")
