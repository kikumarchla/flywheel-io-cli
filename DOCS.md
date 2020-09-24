# `fw`

Flywheel CLI.

**Usage**:

```console
fw [OPTIONS] COMMAND [ARGS]...
```

**Options**:

* `-v, --verbose`: Increase the verbosity of messages.
* `-V, --version`: Display this application version.
* `--install-completion`: Install completion for the current shell.
* `--show-completion`: Show completion for the current shell,
to copy it or customize the installation.
* `--help`: Show this message and exit.

**Commands**:

* `login`: Login to Flywheel and save api key.
* `logout`: Logout and remove saved api key.
* `status`: Display login status.

## `fw login`

Login to Flywheel and save api key.

**Usage**:

```console
fw login [OPTIONS] API_KEY
```

**Arguments**:

* `API_KEY`: [required]

**Options**:

* `--help`: Show this message and exit.

## `fw logout`

Logout and remove saved api key.

**Usage**:

```console
fw logout [OPTIONS]
```

**Options**:

* `--help`: Show this message and exit.

## `fw status`

Display login status.

**Usage**:

```console
fw status [OPTIONS]
```

**Options**:

* `--help`: Show this message and exit.
