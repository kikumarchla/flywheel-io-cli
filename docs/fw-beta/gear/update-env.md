# `gear update-env`

In Flywheel, the environment provided in the manifest _override_ any environment
specified in the Dockerfile.  This can be counterintuitive, so this command allows you
to specify environment in the Dockerfile (as usual) and then populates this environment
in the manifest to avoid environment differences between local and Flywheel gear runs.

{{usage}}

## Ignoring certain environment variables

By default, `gear update-env` ignores the variables `TERM`, `HOSTNAME`, `LSCOLORS`, and
`HOME` as these are rarely useful in the gear.

You can customize the ignored variables by using the `--ignore` option. This option
takes a variable name, an optional `=`, and then a value that can be either `yes` or
`no` (case-insensitive).  It can be used multiple times and will by default add
variables to the ignore list (`--ignore <var>`) but can also remove variables from the
ignore list (`--ignore HOME=no`)
