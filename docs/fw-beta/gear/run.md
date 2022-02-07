# `gear run`

{{usage}}

## Gears

Flywheel gears run with the following directory structure.
.
├── config.json             # Config file
├── manifest.json           # Gear manifest
├── input                   # Input directory
│   ├── ...
│   └── input1              # Input1
│       └── input1.nii.gz   # File for Input1
├── output                  # Output directory
└── work                    # Working directory
Therefore to mimic a flywheel gear structure, this should be
present locally and mounted into the container that runs the gear.

## Using with `job pull`

The above structure will already be present, so you can run `gear run` directly from
that directory

## Using with `gear config`

After building the config, you first run `gear run --prepare` which will by default
create a gear run directory. Subsequently you can run `gear run` by passing in the gear
run directory.
