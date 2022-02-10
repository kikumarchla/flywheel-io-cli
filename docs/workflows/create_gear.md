# Create a gear

This tutorial walks through creating a very simple gear using `fw-beta`

## Setup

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

## Creating a simple gear

In our directory where we want to create the gear, we can simply run [`fw-beta gear
create`](/fw-beta/gear/create) and enter the prompts we want.:

{{asciinema("create_gear.rec", rows="8")}}
