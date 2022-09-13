"""Manage site configuration and resources."""
from ...patch import FWTyper
from . import storage

admin = FWTyper(name="admin", help=__doc__)

storage_cmd = FWTyper(help="Manage external storages for hosted exports")
storage_cmd.add_command(storage.create)
storage_cmd.add_command(storage.list_, name="list")
storage_cmd.add_command(storage.get)
storage_cmd.add_command(storage.delete)

admin.add_command(storage_cmd, name="storage")
admin.add_command(storage_cmd, name="storages", alias_of="storage")
