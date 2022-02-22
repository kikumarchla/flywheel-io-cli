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

### Validate Manifest

Use this option as a flag to validate the manifest in the current directory.

## Common gear workflows

### Create a gear

This tutorial walks through creating a very simple gear using `fw-beta`

#### Setup

Say you have a script that takes a dicom archive, modifies one tag across the archive,
and re-saves that dicom.

That script could look like this in python using
[fw-file](https://gitlab.com/flywheel-io/tools/lib/fw-file).

`modify_dicom.py`:

```python
import sys
import zipfile
from fw_file.dicom import DICOMCollection
from pathlib import Path

def main(dicom_path):
    if zipfile.is_zipfile(dicom_path):
        # Load dicoms
        dcms = DICOMCollection.from_zip(dicom_path)
        # Modify PatientName
        dcms.set('PatientName', 'Anonymized')
        # Overwrite existing archive
        dcms.to_zip(dicom_path)
        print('success')
    else:
        # Single dicom
        dcm = DICOM(dicom_path)
        # Modify PatientName
        dcm.PatientName = 'Anonymized'
        # Overwrite existing dicom
        dcm.save(dicom_path)
        print('success')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: modify_dicom.py [path]")
        sys.exit(1)
    path = Path(sys.argv[1:])
    if not (path.exists() and path.is_file()):
        print("Usage: modify_dicom.py [path]")
        sys.exit(1)

    main(path)
```

This is a simple script that just replaces the `PatientName` attribute of the DICOM(s)
to be `Anonymized`.

#### Initializing the gear template with `gear create`

In our directory where we want to create the gear, we can simply run [`fw-beta gear
create`](/fw-beta/gear/create) and enter the prompts we want.  NOTE: I can also pass in
anything I know already as a flag, such as author below.

{{asciinema("create_gear.rec", rows="15")}}

This created a directory with the following structure:

```bash
.
├── Dockerfile
├── manifest.json
├── requirements.txt
└── run.py
```

I can build this directly, but first I want to modify my script to work as a gear.

#### Modifying run.py

I want to get my `modify_dicom.py` script to work as a gear.
Since `modify_dicom.py` is pretty small, I'll just add it to the `run.py` script.  In
order to that, I'll need to do a few things:

* The only thing I really care about in this script is the `main` function which
  actually modifies the dicom.  The rest is all set upSo I'll change this function name
  to `modify_dicom` and add it to the `run.py` file
* I'll also copy over my imports from `modify_dicom.py`, namely `fw_file` and `zipfile`
* And finally, I'll modify the `main` function to pass my input file into `modify_dicom`

These leave `run.py` looking like this:

```python
#!/usr/bin/env python
from flywheel_gear_toolkit import GearToolkitContext
# See docs at https://flywheel-io.gitlab.io/public/gear-toolkit/index.html

import zipfile
from fw_file.dicom import DICOMCollection
from pathlib import Path

def modify_dicom(dicom_path):
    if zipfile.is_zipfile(dicom_path):
        # Load dicoms
        dcms = DICOMCollection.from_zip(dicom_path)
        # Modify PatientName
        dcms.set('PatientName', 'Anonymized')
        # Overwrite existing archive
        dcms.to_zip(dicom_path)
        print('success')
    else:
        # Single dicom
        dcm = DICOM(dicom_path)
        # Modify PatientName
        dcm.PatientName = 'Anonymized'
        # Overwrite existing dicom
        dcm.save(dicom_path)
        print('success')


def main(context):
    # Get input defined in manifest
    input_file = context.get_input_path("input-file")
    modify_dicom(input_file)

if __name__ == '__main__':
    # Initialize Gear Toolkit context
    with GearToolkitContext() as context:
        context.init_logging()
        main(context)
```

#### Building the gear

The one other thing I'll need to do is add `fw-file` to my `requirements.txt` so that
gets installed in the docker container.

```bash
$ cat -p requirements.txt
flywheel-gear-toolkit
fw-file
```

Now that I've updated `run.py`, and since I don't need to update the manifest (the
template has one input and my gear requires one input), I'm ready to build the gear,
which I can do with [`gear build`](./gear/build):

{{asciinema("build_gear.rec", rows="30")}}

#### Uploading the gear

Finally, now that the gear is built, I can upload it to my site:

{{asciinema("upload_gear.rec", rows="30")}}
