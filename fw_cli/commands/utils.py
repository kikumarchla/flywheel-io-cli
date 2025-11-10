# ruff: noqa: PLC0415
"""Utility commands."""

from ..parser import Command
from . import args


def cmd_import_deid(args):
    r"""Test de-identification on the given file.

    Examples:
    fw-beta utils deid series/000001.DCM \
        --project fw://group/Project

    fw-beta utils deid series/000001.DCM \
        --deid-profile profile.yml

    fw-beta utils deid series/000001.DCM \
        --deid-profile profile.yml \
        --output - | dcmdump -
    """
    from ..xfer.imports import deid

    deid(
        src=args.src,
        project=args.project,
        deid_profile_path=args.deid_profile,
        output=args.output,
    )


utils_command = Command(
    name="utils",
    aliases=["util"],
    description="Utility commands",
)

utils_command.add(
    "deid",
    func=cmd_import_deid,
    arguments=[
        {
            "names": ["src"],
            "metavar": "SRC",
            "help": "File path to do de-identification on",
        },
        args.project_arg(required=False, help_suffix=" to use deid profile from"),
        {
            "names": ["--deid-profile"],
            "dest": "deid_profile",
            "metavar": "PATH",
            "help": "Local deid profile to use",
        },
        {
            "names": ["-o", "--output"],
            "dest": "output",
            "metavar": "DST",
            "help": "Destination file to save the de-identified data to",
        },
    ],
)
