"""Manage site configuration and resources."""

from ..parser import OUTPUT_ARG, Command, boolean_flag


def cmd_storage_create(args):
    r"""Register a storage for imports and exports.

    Examples:
    fw-beta admin storage create \
        --url "s3://bucket?access_key_id=...&secret_access_key=..."
    fw-beta admin storage create --url "gs://bucket?application_credentials=..."
    fw-beta admin storage create --url "az://account/container?access_key=..."

    URLs:
    _Type_  _Format_               _Params_
    Amazon  s3://bkt[/pfx]         access_key_id, secret_access_key
    Google  gs://bkt[/pfx]         application_credentials
    Azure   az://acct/cont[/pfx]   access_key

    Creds:
    Credentials may be provided explicitly with query-params as in the examples
    above or can be inferred from environment variables listed below.

    AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY
    GOOGLE_APPLICATION_CREDENTIALS  (may be a filepath)
    AZURE_ACCESS_KEY
    """
    from ..xfer.storages import storage_create

    storage_create(
        url=args.url,
        provider=args.provider,
        label=args.label,
        group=args.group,
        project=args.project,
        connector=args.connector,
        mode=args.mode,
        scan=args.scan,
        wait=args.wait,
    )


def cmd_storage_list(args):
    """List storages.

    Examples:
    fw-beta admin storages list --filter status_check=success
    """
    from ..xfer.storages import storage_list

    storage_list(
        filters=args.filters,
        sort=args.sort,
        after_id=args.after_id,
        limit=args.limit,
        output=args.output,
    )


def cmd_storage_get(args):
    """Get storage by ID.

    Examples:
    fw-beta admin storage get <STORAGE>.
    """
    from ..xfer.storages import storage_get

    storage_get(
        storage_id=args.storage_id,
        output=args.output,
    )


def cmd_storage_update(args):
    """Update an existing storage by ID.

    Examples:
    fw-beta admin storage update <STORAGE> --label "My Storage"
    fw-beta admin storage update <STORAGE> --config access_key=newkey
    fw-beta admin storage update <STORAGE> --mode import --scan
    """
    from ..xfer.storages import storage_update

    storage_update(
        storage_id=args.storage_id,
        label=args.label,
        config_updates=args.config,
        mode=args.mode,
        scan=args.scan,
        wait=args.wait,
    )


def cmd_storage_delete(args):
    """Delete a storage by ID.

    Examples:
    fw-beta admin storage delete <STORAGE>
    """
    from ..xfer.storages import storage_delete

    storage_delete(storage_id=args.storage_id)


storage_command = Command(
    name="storage",
    aliases=["storages"],
    description="Manage external storages for hosted exports",
)

storage_command.add(
    "create",
    func=cmd_storage_create,
    arguments=[
        {"names": ["-u", "--url"], "metavar": "URL", "help": "Storage connection URL"},
        {
            "names": ["--provider"],
            "metavar": "PRVD",
            "help": "Create storage from existing core-api storage provider",
        },
        {
            "names": ["--label"],
            "metavar": "TXT",
            "help": "Label to assign to the storage [default: generated]",
        },
        {
            "names": ["-g", "--group"],
            "metavar": "GRP",
            "help": "Group to bind storage use and permissions to",
        },
        {
            "names": ["-p", "--project"],
            "metavar": "PRJ",
            "help": "Project to bind storage use and permissions to",
        },
        {
            "names": ["--connector"],
            "metavar": "ID",
            "help": "Connector to attach the storage to",
        },
        {
            "names": ["-m", "--mode"],
            "metavar": "M",
            "default": "all",
            "choices": ["all", "import", "export"],
            "help": "Set mode to allow only imports or exports [all|import|export]",
        },
        *boolean_flag(
            "scan",
            help_on="Scan files for malware when importing from the storage",
            help_off="Don't scan files for malware when importing from the storage",
        ),
        *boolean_flag(
            "wait",
            default=True,
            help_on="Wait for the status check to finish before exit",
            help_off="Don't wait for the status check to finish before exit",
        ),
    ],
)
storage_command.add(
    "list",
    func=cmd_storage_list,
    arguments=[
        {
            "names": ["--filter"],
            "action": "append",
            "dest": "filters",
            "metavar": "EXPR",
            "help": "Filter storages using expressions",
        },
        {
            "names": ["--sort"],
            "metavar": "FIELD",
            "help": "Sort results by the given field[:order]",
        },
        {
            "names": ["--after-id"],
            "dest": "after_id",
            "metavar": "ID",
            "help": "Page token to show results after",
        },
        {
            "names": ["--limit"],
            "type": int,
            "default": 25,
            "metavar": "INT",
            "help": "Page limit",
        },
        OUTPUT_ARG,
    ],
)
storage_command.add(
    "get",
    func=cmd_storage_get,
    arguments=[
        {
            "names": ["storage_id"],
            "metavar": "STORAGE",
            "help": "Storage ID to show the details for",
        },
        OUTPUT_ARG,
    ],
)
storage_command.add(
    "update",
    func=cmd_storage_update,
    arguments=[
        {"names": ["storage_id"], "metavar": "STORAGE", "help": "Storage ID to update"},
        {
            "names": ["--label"],
            "metavar": "TXT",
            "help": "Label to assign to the storage",
        },
        {
            "names": ["--config"],
            "action": "append",
            "dest": "config",
            "metavar": "KEY=VAL",
            "help": "Storage config options",
        },
        {
            "names": ["-m", "--mode"],
            "metavar": "M",
            "choices": ["all", "import", "export"],
            "help": "Set mode to allow only imports or exports [all|import|export]",
        },
        *boolean_flag(
            "scan",
            help_on="Scan files for malware when importing from the storage",
            help_off="Don't scan files for malware when importing from the storage",
        ),
        *boolean_flag(
            "wait",
            default=True,
            help_on="Wait for the status check to finish before exit",
            help_off="Don't wait for the status check to finish before exit",
        ),
    ],
)
storage_command.add(
    "delete",
    func=cmd_storage_delete,
    arguments=[
        {
            "names": ["storage_id"],
            "metavar": "STORAGE",
            "help": "Storage ID to delete",
        },
    ],
)

admin_command = Command(
    name="admin",
    description="Manage site configuration and resources",
)
admin_command.add(storage_command)
