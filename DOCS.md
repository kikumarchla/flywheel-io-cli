# `fw`

Flywheel command line interface.

Environment variables:
- FW_CLI_LOG_DIR: Log directory. [~/.fw/logs]
- FW_CLI_LOG_BACKUP_COUNT: Keep logs of the previous N execution. [20]

**Usage**:

```console
$ fw [OPTIONS] COMMAND [ARGS]...
```

**Options**:

* `--dotenv PATH`: Dotenv config file to load.  [default: .env]
* `-I, --no-interaction`: Run in non-interactive mode.
* `-v, --verbose`: Increase the verbosity of messages.
* `-V, --version`: Display this application version.
* `--completion`: Show completion for the current shell.
* `--help`: Show this message and exit.

**Commands**:

* `login`: Login to Flywheel and save as a login...
* `logout`: Remove currently active/specified/all login...
* `status`: Display information about the currently...
* `ls`: List flywheel containers/files command.
* `update`: Update CLI itself.

## `fw login`

Login to Flywheel and save as a login profile.

When using an existing profile then that profile will be activated
and this command won't ask for an api key otherwise a new login
profile will be created and saved with the specified name.
The default profile name is `default`.

Environment variables:
- FW_CLI_API_KEY: api key, skip prompt if specified

**Usage**:

```console
$ fw login [OPTIONS]
```

**Options**:

* `-p, --profile NAME`: Login profile name.  [default: default]
* `-l, --list`: List available login profiles.
* `--help`: Show this message and exit.

## `fw logout`

Remove currently active/specified/all login profile(s).

**Usage**:

```console
$ fw logout [OPTIONS]
```

**Options**:

* `-p, --profile NAME`: Login profile name.
* `-a, --all`: Remove all login profiles.
* `--help`: Show this message and exit.

## `fw status`

Display information about the currently active login profile.

**Usage**:

```console
$ fw status [OPTIONS]
```

**Options**:

* `--help`: Show this message and exit.

## `fw ls`

List flywheel containers/files command.

**Usage**:

```console
$ fw ls [OPTIONS] [PATH]
```

**Arguments**:

* `[PATH]`

**Options**:

* `--help`: Show this message and exit.

## `fw update`

Update CLI itself.

Update to the latest version that compatible with Flywheel Core
if no version specified or update to a specific version.

IMPORTANT that specifying the version manually may result
compatibility issues.

**Usage**:

```console
$ fw update [OPTIONS] [VERSION]
```

**Arguments**:

* `[VERSION]`: The version to update to. Defaults to less than equal to Flyhweel Core MINOR.MAJOR.

**Options**:

* `--help`: Show this message and exit.
