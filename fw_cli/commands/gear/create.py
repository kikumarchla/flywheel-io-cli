"""Gear create module."""
import functools
import inspect
import json
import logging
import re
import shutil
import subprocess
import textwrap
import typing as t
from pathlib import Path

import typer
from jinja2 import Environment, FileSystemLoader, select_autoescape
from rich import print as rprint
from rich.prompt import Prompt

from ...exceptions import Error
from ...styles import cyan, green, yellow
from .utils import GearCategory, StrEnum

log = logging.getLogger(__name__)


images = [
    "python:3.8-buster",
    "python:3.7-buster",
    "flywheel/python:main",
    "flywheel/python-gdcm:main",
    "ubuntu:latest",
    "neurodebian:latest",
]
im_joined = "\n".join(
    textwrap.wrap(
        " | ".join(images), width=70, break_long_words=False, break_on_hyphens=False
    )
)


class Template(StrEnum):
    """Enum of template types."""

    basic = "basic"
    flywheel_poetry = "flywheel_poetry"
    flywheel_poetry_qa = "flywheel_poetry_qa"


NAME_RE = re.compile(r"^[a-z0-9\-]{1,100}$")
LABEL_RE = re.compile(r"^[a-zA-Z0-9\- ]{1,100}$")


@functools.cache
def have_git() -> bool:
    """Helper function to see if git is available."""
    try:
        subprocess.check_output(["which", "git"])
        return True
    except subprocess.CalledProcessError:  # pragma: no cover
        return False


def get_author() -> str:
    """Helper function to get author string from git if available."""
    default = "Firstname Lastname <email@example.com>"
    name = b""
    email = b""
    if not have_git():
        return default
    try:
        name = subprocess.check_output(["git", "config", "--get", "user.name"])
        email = subprocess.check_output(["git", "config", "--get", "user.email"])
    except subprocess.CalledProcessError:
        log.debug("Couldn't get author name or email.", exc_info=True)
    res = ""
    if name and email:
        name_str = name.decode("utf-8").strip("\n")
        email_str = email.decode("utf-8").strip("\n")
        res = f"{name_str} <{email_str}>"
    if res:
        return res
    return default


def gear_create(  # pylint: disable=too-many-arguments,too-many-locals
    directory: Path = typer.Argument(
        Path.cwd(), help="Directory to create gear in (optional, default=$PWD)"
    ),
    label: str = typer.Option(
        "My new gear",
        "-l",
        "--label",
        prompt=True,
        help="Enter a Human friendly label for your gear (see details above).",
    ),
    name: str = typer.Option(
        "new-gear",
        "-n",
        "--name",
        prompt=True,
        help="Enter a machine friendly name for your gear (see details above).",
    ),
    author: str = typer.Option(
        get_author(),
        "-a",
        "--author",
        prompt=True,
        help="Enter a gear author, e.g. `Firstname Lastname <name@email.com>",
    ),
    image: str = typer.Option(
        "",
        "-i",
        "--image",
        help="Base image from choice (see image details above) or custom image.",
    ),
    template: str = typer.Option(
        "",
        "-t",
        "--template",
        help="Template for building gear (see template details above)",
    ),
    category: str = typer.Option(
        "",
        "-c",
        "--category",
        help=("Gear category." + cyan(f"\nOne of ({'|'.join(GearCategory)})")),
    ),
    description: str = typer.Option(
        "Awesome new gear",
        "-d",
        "--description",
        help="Gear description.",
        prompt=True,
    ),
    sdk_enabled: bool = typer.Option(
        False, "-s", "--sdk", help="Enable SDK usage in this gear", prompt=True
    ),
    sdk_readonly: bool = typer.Option(
        False, "--sdk-readonly", help="Make SDK read-only in this gear. Implies `--sdk`"
    ),
    cite: str = typer.Option(
        "", "--cite", help="Gear citation information.", prompt=True
    ),
    lic: str = typer.Option("MIT", "--license", help="Gear license, defaults to MIT."),
    url: str = typer.Option("", "--url", help="Project source URL."),
) -> None:
    """Create a new gear for development.

    Summary:

    Create a new gear in the specified directory using the specified template,
    base docker image, and provided information.

    Details:

        Gear name vs. label:
            The gear name is a machine readable name for the gear, may only
            contain lowercase letters, numbers, and hyphens.

            The gear label is a human readable name for the gear, and what will
            show up in the Flywheel UI, this can contain Letters, numbers,
            hyphens and spaces

        Templates:
            Basic
                The basic template provides a barebones template for building a
                gear with simply a manifest, Dockerfile, a requirements.txt
                and a python entrypoint.

            Flywheel Poetry
                A much more involved template that includes a number of Flywheel
                best practices for gear development, contains
                    * Package organization
                        * Main entrypoint
                        * Package split into main.py for main logic, and
                        parser.py to parse the GearToolkitContext
                        * Tests directory for testing
                        * Docs for documentation
                    * Poetry for dependency management
                    * CI: pre-commit and .gitlab-ci.yaml (see CONTRIBUTING.md
                    for details)

            Flywheel Poetry QA
                Similar to Flywheel Poetry, but uses a different, more
                standardized CI approach and has more strict code-quality
                requirements in terms of formatting, linting, and typing.

        Images:
            Base python
                Contains only python and pip
                * python:3.8-buster
                * python:3.7-buster
            Flywheel maintained python images
                * flywheel/python:main
                    * Contains poetry, and other tools such as vim, jq, yq,
                    curl, git.
                * flywheel/python-gdcm:main
                    * Extends fw_python but also contains GDCM (C++ dicom
                    library) python library.
            Linux
                Base linux images.
                * ubuntu:latest
                * neurodebian:latest
    """
    # pylint: disable=too-many-branches
    if (directory / "manifest.json").exists():
        rprint(yellow("Manifest already exists in {directory}.  Exiting."))
        return
    if not image:
        image = Prompt.ask(
            green("\nEnter image one of ")
            + f"\n({im_joined})\n "
            + "or any other image name, "
            + green(r"\[default: python:3.8-buster]")
        )
        rprint("\n")
        if not image:
            image = "python:3.8-buster"
    if not NAME_RE.match(name):
        raise Error(
            "Gear name is invalid, must contain only lowercase "
            "letters, numbers, and hyphens"
        )
    if not LABEL_RE.match(label):
        raise Error(
            "Gear label is invalid, must contain only " "letters, numbers, and hyphens"
        )
    if not template:
        template = Prompt.ask("Choose a gear template", choices=list(Template.keys()))
        rprint("\n")
    if template not in Template.keys():
        raise Error(f"Unknown template {template}, choose one of ({Template})")
    if not category:
        category = Prompt.ask(
            "Choose a gear category", choices=list(GearCategory.keys())
        )
        rprint("\n")
    if category not in GearCategory.keys():
        raise Error(f"Unknown category {category}, choose one of ({GearCategory})")
    rprint(green(f"Using docker image '{image}' with template '{template}'"))
    manifest: dict[str, t.Any] = {
        "author": author,
        "cite": cite,
        "command": "./run.py",
        "config": {},
        "description": description,
        "environment": {},
        "custom": {
            "gear-builder": {
                "image": f"{name}:0.1.0",
                "category": category,
            },
            "flywheel": {"show-job": True},
        },
        "inputs": {
            "input-file": {
                "base": "file",
                "optional": False,
                "description": "Input file for the gear",
            },
        },
        "label": label,
        "name": name,
        "source": url,
        "url": url,
        "license": lic,
        "version": "0.1.0",
    }
    if sdk_enabled or sdk_readonly:
        api_key = {"api-key": {"base": "api-key", "read-only": sdk_readonly}}
        manifest["inputs"].update(api_key)
    if template == Template.basic:
        basic_template(directory, manifest, image)
    elif template == Template.flywheel_poetry:
        proj_path = "flywheel-io/flywheel-apps/utils/skeleton.git"
        git_template(proj_path, directory, manifest, image, branch="mustache-format")
    elif template == Template.flywheel_poetry_qa:
        proj_path = "flywheel-io/flywheel-apps/templates/skeleton-qa-ci.git"
        git_template(proj_path, directory, manifest, image)
    rprint("Done, now build your gear with `gear build`")


def basic_template(directory: Path, manifest: dict, image: str):
    """Basic template implementation."""
    with open(directory / "manifest.json", "w", encoding="utf-8") as fp:
        json.dump(manifest, fp, indent=2)

    with open(directory / "run.py", "w", encoding="utf-8") as fp:
        run_file = """
        #!/usr/bin/env python
        from flywheel_gear_toolkit import GearToolkitContext
        # See docs at https://flywheel-io.gitlab.io/public/gear-toolkit/index.html

        def main(context):
            # Get input defined in manifest
            input_file = context.get_input_path("input-file")

            print(f"I found an input 'input_file' at {input_file}")

        if __name__ == '__main__':
            # Initialize Gear Toolkit context
            with GearToolkitContext() as context:
                context.init_logging()
                main(context)
        """
        fp.write(inspect.cleandoc(run_file))

    with open(directory / "Dockerfile", "w", encoding="utf-8") as fp:
        dockerfile = f"""
            FROM {image} as base

            ENV FLYWHEEL=/flywheel/v0
            WORKDIR ${{FLYWHEEL}}

            COPY run.py requirements.txt ${{FLYWHEEL}}/

            RUN pip install -r requirements.txt

            RUN chmod +x run.py
            ENTRYPOINT ["./run.py"]
            """
        fp.write(inspect.cleandoc(dockerfile))

    with open(directory / "requirements.txt", "w", encoding="utf-8") as fp:
        fp.write("flywheel-gear-toolkit\n")


def git_template(  # pylint: disable=too-many-locals
    proj_path: str,
    directory: Path,
    manifest: dict,
    image: str,
    branch: t.Optional[str] = None,
):
    """Handler for flywheel_poetry template."""
    if not have_git():
        raise Error("Cannot use this template without `git` installed.")
    if (directory / "templates").exists():
        raise Error(f"Destination {directory} already contains template folder.")
    add_branch: list[str] = []
    if branch:
        add_branch = ["--branch", branch]
    cmd: list[str] = [
        "git",
        "clone",
        "--depth",
        "1",
        *add_branch,
        f"https://gitlab.com/{proj_path}",
        str(directory / "templates"),
    ]
    try:
        subprocess.check_output(cmd)
        # Remove origin
        subprocess.check_output(
            ["git", "remote", "remove", "origin"], cwd=str(directory / "templates")
        )
    except subprocess.CalledProcessError as exc:
        raise Error(f"Could not clone repository: ({exc})") from exc
    render_files: dict[str, str] = {
        "pyproject.toml": "pyproject.toml",
        "run.py.j2": "run.py",
        "Dockerfile": "Dockerfile",
        "README.md": "README.md",
    }
    for item in (directory / "templates").glob("*"):
        if item.name in render_files:
            continue
        shutil.move(item, directory)
    env = Environment(
        loader=FileSystemLoader(searchpath=(directory / "templates")),
        autoescape=select_autoescape(),
    )
    gear_package = manifest["name"].replace("-", "_")
    ctx = {
        "gear_label": manifest["label"],
        "gear_name": manifest["name"],
        "image": image,
        "gear_package": gear_package,
        "description": manifest["description"],
    }
    for name, out_file in render_files.items():
        template = env.get_template(name)
        with open(directory / out_file, "w", encoding="utf-8") as fp:
            fp.write(template.render(ctx))
    with open(directory / "manifest.json", "w", encoding="utf-8") as fp:
        json.dump(manifest, fp, indent=2)
    shutil.move(directory / "fw_gear_skeleton", directory / f"fw_gear_{gear_package}")
    shutil.rmtree(directory / "templates")
    rprint(
        green(
            "Successfully initialized template repo, use `git remote add origin "
            "<url>` to link to existing remote repository."
        )
    )
