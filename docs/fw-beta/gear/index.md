# `gear`

{{usage}}

## Gear option commands

### Enable/Disable

Use these options by passig a gear name, gear name and version or gear id.  This will
enable or disable the matching gear and if multiple are matched will render a table from
you can choose which gears to enable/disable.

NOTE: Enable/Disable don't _search_ for gears like `gear list`, they will only match a
specific gear name (+version) or id.

### Version

This option can be used as a flag and will simply print out the version from the gear in
the current director as found in the manifest.  You can also use this option with one
argument and it will update the gear in the current directory to the specified version.

## Validate Manifest

Use this option as a flag to validate the manifest in the current directory.
