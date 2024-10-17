# `gear run`

Run Flywheel gear locally

{{asciinema("run_gear.rec", rows="30")}}

{{usage}}

## Gear info

Flywheel gears run with the following directory structure.

```bash
.
├── config.json             # Config file
├── manifest.json           # Gear manifest
├── input                   # Input directory
│   ├── ...
│   └── input1              # Input1
│       └── input1.nii.gz   # File for Input1
├── output                  # Output directory
└── work                    # Working directory
```

Therefore to mimic a flywheel gear structure, this should be
present locally and mounted into the container that runs the gear.

## Using with `job pull`

`job pull` pulls a job for a gear that has _already_ run on Flywheel, therefore every
component of the above gear structure will already be present, so you can run `gear run`
directly from that directory

## Using with `gear config`

`gear config` allows you to build a gear config.json from scratch.  This is useful if
you are developing a gear that hasn't been run on Flywheel yet.

Since the gear hasn't been run yet, after building the config, you first run `gear run
--prepare` which create the above directory structure. Subsequently you can run `gear
run` by passing in the gear run directory.

## Pass-through Arguments

All arguments and options that can be passed to a `docker run` or `podman run` command
can also be passed to the `gear run` command as pass-through arguments. Pass-through
arguments should be prepended by `--` (see example below). These arguments will NOT
be validated by the Flywheel CLI. It is the responsibility of the user to verify the
correctness and safety of any pass-through arguments.

Example: Run a gear with GPU support

`gear run $EXAMPLE_GEAR_DIRECTORY -- --gpus all`

Note the lone double dash `--` that separates `gear run` arguments from pass-through
arguments.

Example: Inject additional environment variables on gear run

`gear run $EXAMPLE_GEAR_DIRECTORY -- -e MYVAL=EXAMPLE_ENV_VAR`
