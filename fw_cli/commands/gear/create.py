"""Gear create module."""

import functools
import json
import logging
import re
import shutil
import subprocess as sp
import textwrap
import typing as t
from pathlib import Path

import typer
from jinja2 import Environment, FileSystemLoader, meta, select_autoescape
from rich import print as rprint
from rich.prompt import Prompt
from rich.text import Text

from ...exceptions import Error
from ...styles import bold, cyan, green, magenta, yellow
from .utils import StrEnum, run_cmd

log = logging.getLogger(__name__)


class Template(StrEnum):
    """Enum of template types."""

    intro_tutorial = "intro_tutorial"
    flywheel_poetry = "flywheel_poetry"


template_repo_path = "flywheel-io/scientific-solutions/etc/utils"

template_repo_names: dict[str, str] = {
    "intro_tutorial": "gear-building-tutorial-utils",
    "flywheel_poetry": "skeleton-utils",
}

template_repo_branches: dict[str, str] = {
    "intro_tutorial": "GEAR-7353-hello-world-gear-template",
    "flywheel_poetry": "mustache-format",
}

images = [
    "python:3.12-buster",
    "python:3.10-buster",
    "flywheel/python:3.12-alpine",
    "flywheel/python:3.12-debian",
    "ubuntu:latest",
    "neurodebian:latest",
]

NAME_RE = re.compile(r"^[a-z0-9\-]{1,100}$")
LABEL_RE = re.compile(r"^[a-zA-Z0-9\- ]{1,100}$")


@functools.lru_cache()
def have_git() -> bool:
    """Helper function to see if git is available."""
    try:
        run_cmd(["git", "-v"], check=True, capture_output=True)
        return True
    except (FileNotFoundError, sp.CalledProcessError):  # pragma: no cover
        return False


def get_author() -> str:
    """Helper function to get author string from git if available."""
    default = "Firstname Lastname <email@example.com>"
    name, email = b"", b""
    if not shutil.which("git"):
        return default
    try:
        run_cmd = sp.check_output
        name = run_cmd(["git", "config", "--get", "user.name"])
        email = run_cmd(["git", "config", "--get", "user.email"])
    except sp.CalledProcessError:
        log.debug("Couldn't get author name or email.", exc_info=True)
    res = ""
    if name and email:
        name_str = name.decode("utf-8").strip("\n")
        email_str = email.decode("utf-8").strip("\n")
        res = f"{name_str} <{email_str}>"
    if res:
        return res
    return default


def fetch_json_from_local(tmpl_dir: Path) -> str:
    """Helper function to fetch manifest.json from cloned template."""
    manifest_file = tmpl_dir / "manifest.json"
    if not manifest_file.exists():
        raise FileNotFoundError(f"manifest.json not found in {tmpl_dir}")

    with open(manifest_file, "r") as file:
        json_data = json.load(file)

    return json.dumps(json_data)


def extract_jinja_variables(template_str: str) -> list:
    """Helper function to extract Jinja variables from a template string."""
    env = Environment()
    parsed_content = env.parse(template_str)
    return list(meta.find_undeclared_variables(parsed_content))


def list_to_choices(lst: list[str]) -> str:
    """Convert list to string to mimic typer choices."""
    return "\n".join(
        textwrap.wrap(
            " | ".join(lst), width=70, break_long_words=False, break_on_hyphens=False
        )
    )


def clone_template_repo(
    proj_path: str, directory: Path, branch: t.Optional[str] = None
) -> Path:
    """Clone a template repository from GitLab."""
    if not have_git():
        raise Error("Cannot use this template without `git` installed.")
    tmpl_dir = directory / "templates"
    if tmpl_dir.exists():
        raise Error(f"Destination {directory} already contains template folder.")
    add_branch: list[str] = []
    if branch:
        add_branch = ["--branch", branch]
    url = f"https://gitlab.com/{proj_path}"
    clone_cmd = ["git", "clone", "--depth", "1", *add_branch, url, str(tmpl_dir)]
    try:
        run_cmd(clone_cmd)
        run_cmd(["git", "remote", "remove", "origin"], cwd=str(tmpl_dir))
    except sp.CalledProcessError as exc:
        raise Error(f"Could not clone repository: ({exc})") from exc
    print(f"Cloned template repository to {tmpl_dir}")
    return tmpl_dir


def gear_create(  # noqa: PLR0912, PLR0913, PLR0915
    directory: Path = typer.Argument(
        Path.cwd(), help="Directory to create gear in (optional, default=$PWD)"
    ),
    template: str = typer.Option(
        "",
        "-t",
        "--template",
        prompt=Text("Choose a gear template")
        .append(" [", style="green")
        .append(f"{list_to_choices(list(Template.keys()))}", style="green")
        .append("] ", style="green")
        .append("(required)", style="bold magenta"),
        help="Template for building gear (see template details above)",
    ),
) -> None:
    """Create a new gear for development.

    Create a new gear in the specified directory using the specified template,
    base docker image, and provided information.
    """
    rprint(cyan("Running new version of gear create."))
    if (directory / "manifest.json").exists():
        rprint(yellow(f"Manifest already exists in {directory}.  Exiting."))
        return
    if not template:
        template = Prompt.ask(
            "Choose a gear template"
            + green(" [")
            + green(f"{list_to_choices(list(Template.keys()))}")
            + green("] ")
            + bold(magenta("(required)"))
        )
        rprint("\n")
    if template not in Template.keys():
        raise Error(
            f"Unknown template {template}, choose one of {list(Template.keys())}"
        )
    else:
        rprint(f"Using template: {template}")

    proj_path = template_repo_path + "/" + template_repo_names[template] + ".git"
    branch = template_repo_branches[template]

    tmpl_dir = clone_template_repo(proj_path, directory, branch=branch)

    json_data = fetch_json_from_local(tmpl_dir)
    json_str = json.dumps(json_data)
    jinja_variables = extract_jinja_variables(json_str)
    template_fields = {}
    for var in jinja_variables:
        # Try to get author from git if available
        # If returned author_value is the default, prompt for input
        if var == "author":
            author_value = get_author()
            if author_value == "Firstname Lastname <email@example.com>":
                value = Prompt.ask(f"Enter value for {var}")
            else:
                value = author_value
        else:
            value = Prompt.ask(f"Enter value for {var}")
        template_fields[var] = value
    print(f"Gear Name: {template_fields['author']}")  ## Debugging

    if template != Template.intro_tutorial:
        if not image:  # noqa: F821
            image = Prompt.ask(
                "Choose a base Docker image"
                + green(" [")
                + green(f"{list_to_choices(images)}")
                + green("] ")
                + bold(magenta("(required)"))
            )
            template_fields["image"] = image
        if not sdk_enabled:  # noqa: F821
            sdk_enabled = Prompt.ask("Enable SDK usage in this gear", default=False)
            template_fields["sdk_enabled"] = sdk_enabled
            sdk_readonly = Prompt.ask("Make SDK read-only in this gear", default=True)
            template_fields["sdk_readonly"] = sdk_readonly

    flywheel_template(
        template,
        tmpl_dir,
        directory,
        template_fields,
    )
    rprint("Done, now build your gear with `fw-beta gear build`")


def flywheel_template(  # noqa: PLR0913
    gear_template: str,
    tmpl_dir: str,
    directory: Path,
    template_fields: dict,
):
    """Handler for rendering template files."""
    if gear_template == Template.intro_tutorial:
        render_files: dict[str, str] = {
            "README.md": "README.md",
            "manifest.json": "manifest.json",
        }
    else:
        render_files: dict[str, str] = {
            "pyproject.toml": "pyproject.toml",
            "run.py.j2": "run.py",
            "Dockerfile": "Dockerfile",
            "README.md": "README.md",
        }
    for item in tmpl_dir.glob("*"):
        if item.name in render_files:
            continue
        shutil.move(item, directory)
    env = Environment(
        loader=FileSystemLoader(searchpath=tmpl_dir),
        autoescape=select_autoescape(),
    )

    # Render template files
    ctx = template_fields
    for name, out_file in render_files.items():
        template = env.get_template(name)
        with open(directory / out_file, "w", encoding="utf-8") as fp:
            fp.write(template.render(ctx))

    # Remove .git directory to remove any git history
    if (directory / ".git").exists():
        shutil.rmtree(directory / ".git")

    if gear_template != Template.intro_tutorial:
        # Update manifest.json with SDK API key if enabled
        with open(directory / "manifest.json", "w", encoding="utf-8") as fp:
            manifest_data = json.load(fp)
            if template_fields["sdk_enabled"]:
                api_key = {
                    "api-key": {
                        "base": "api-key",
                        "read-only": template_fields["sdk_readonly"],
                    }
                }
                manifest_data["inputs"].update(api_key)
        # Write the updated manifest.json file
        with open(directory / "manifest.json", "w", encoding="utf-8") as fp:
            json.dump(manifest_data, fp, indent=4)
        # Rename the gear skeleton directory to the gear package name
        gear_package = template_fields["name"].replace("-", "_")
        shutil.move(
            directory / "fw_gear_skeleton", directory / f"fw_gear_{gear_package}"
        )
    shutil.rmtree(tmpl_dir)
    msg = (
        "Successfully initialized template repo, use `git remote add origin "
        "<url>` to link to existing remote repository."
    )
    rprint(green(msg))
