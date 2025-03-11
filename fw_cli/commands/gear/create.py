"""Gear create module."""

import functools
import json
import logging
import re
import shutil
import subprocess as sp
import typing as t
from pathlib import Path

import questionary
import requests
import typer
from jinja2 import Environment, FileSystemLoader, meta, select_autoescape
from rich import print as rprint
from rich.prompt import Prompt

from ...exceptions import Error
from ...styles import cyan, green, yellow
from .utils import run_cmd

log = logging.getLogger(__name__)


GITLAB_URL = "https://gitlab.com/api/v4"

TEMPLATE_REPO_PATH = "flywheel-io/scientific-solutions/gears/templates"

deprecated_templates: list = [
    "skeleton-sse-qa-ci",
    "old-bids-app-template",
    "requirements-cow-says",
    "poetry-cow-says",
    "BIDS App Template",  # Needs mustache branch
    "matlab-mcr-cow-says",  # Needs mustache branch
]

template_repo_branches: dict[str, str] = {
    "gear-building-tutorial-template": "mustache-format",
    "skeleton": "GEAR-7354-add-mustache-branch-to-skeleton-template",
}

images = [
    "python:3.12-slim",
    "flywheel/python:3.12-alpine",
    "flywheel/python:3.12-debian",
    "ubuntu:latest",
    "neurodebian:latest",
    "other",
]

suites = [
    "conversion",
    "curation",
    "quality assurance",
    "utility",
    "export",
    "report",
    "image processing",
    "other",
]

categories = [
    "analysis",
    "utility",
    "converter",
    "classifier",
    "qa",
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


def clean_info(info) -> str:
    """Clean up the info string returned by get_template_repo_names()."""
    # Remove the part inside parentheses if present
    info = re.sub(r"\s*\(.*?\)", "", info)
    return info.strip()


def generate_template_doc(
    template_repo_path=TEMPLATE_REPO_PATH, deprecated_templates=deprecated_templates
) -> list:
    """Generate the template documentation string."""
    templates_dict = get_template_repo_names(template_repo_path, deprecated_templates)

    return [f"{name}: {clean_info(info)}" for name, info in templates_dict.items()]


def get_template_repo_names(template_repo_path, deprecated_templates) -> dict[str, str]:
    """Get dictionary of public template repositories names and descriptions from GitLab."""
    # Set path and url for template repositories
    group_path = template_repo_path.replace("/", "%2F")
    url = f"{GITLAB_URL}/groups/{group_path}/projects"

    # Get list of all templates from GitLab
    response = requests.get(url)
    response.raise_for_status()
    templates = response.json()

    # Create a dictionary with project name and project info string
    template_dict = {
        project["name"]: f"{project['description']}" for project in templates
    }

    # Remove deprecated templates from returned template_dict
    return {
        name: info
        for name, info in template_dict.items()
        if name not in deprecated_templates
    }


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
    else:
        add_branch = ["--branch", "mustache-format"]
    url = f"https://gitlab.com/{proj_path}"
    clone_cmd = ["git", "clone", "--depth", "1", *add_branch, url, str(tmpl_dir)]
    try:
        run_cmd(clone_cmd)
        run_cmd(["git", "remote", "remove", "origin"], cwd=str(tmpl_dir))
    except sp.CalledProcessError as exc:
        raise Error(f"Could not clone repository: ({exc})") from exc
    print(f"Cloned template repository to {tmpl_dir}")
    return tmpl_dir


def set_docstring(func):
    """Decorator to set the docstring of a function."""
    func.__doc__ = f"""
    Create a new gear for development.

    Create a new gear in the specified directory using the specified template
    and provided information.

    Available templates:
    {generate_template_doc()}
    """
    return func


@set_docstring
def gear_create(  # noqa: PLR0912, PLR0913, PLR0915
    directory: Path = typer.Argument(
        Path.cwd(), help="Directory to create gear in (optional, default=$PWD)"
    ),
    template: str = typer.Option(
        None,
        "-t",
        "--template",
        help="Template for building gear (see template details above)",
    ),
    gear_label: str = typer.Option(
        None,
        "-l",
        "--label",
        help="Enter a human friendly label for your gear.",
    ),
    gear_name: str = typer.Option(
        None,
        "-n",
        "--name",
        help="Enter a machine friendly name for your gear.",
    ),
) -> None:
    """Create a new gear for development."""
    if not have_git():
        raise Error("Cannot use this template without `git` installed.")
    else:
        rprint(green("Git is installed. Creating a new gear."))
    templates_dict = get_template_repo_names(TEMPLATE_REPO_PATH, deprecated_templates)
    if (directory / "manifest.json").exists():
        rprint(yellow(f"Manifest already exists in {directory}.  Exiting."))
        return
    # Check if no template or unknown template is provided
    if not template or template not in templates_dict.keys():
        # Warn user if unknown template is provided
        if template and template not in templates_dict.keys():
            rprint(
                yellow(
                    f"Unknown template {template}, please choose one of {[*templates_dict.keys()]}"
                )
            )

        # Prompt user to choose a template prompting with the template names and descriptions
        choices = [
            f"{name}: {clean_info(info)}" for name, info in templates_dict.items()
        ]
        selected_choice = questionary.select(
            "Choose a gear template", choices=choices
        ).ask()
        rprint("\n")

        # Extract the template name from the selected choice
        template = selected_choice.split(":")[0].strip()
        rprint(cyan(f"Using template: {template}"))
    else:
        rprint(cyan(f"Using template: {template}"))

    proj_path = TEMPLATE_REPO_PATH + "/" + template + ".git"
    branch = template_repo_branches[template]

    tmpl_dir = clone_template_repo(proj_path, directory, branch=branch)

    json_data = fetch_json_from_local(tmpl_dir)
    json_str = json.dumps(json_data)
    jinja_variables = extract_jinja_variables(json_str)
    jinja_variables.sort()
    template_fields = {}
    for var in jinja_variables:
        # Try to get author from git if available
        # If returned author_value is the default, prompt for input
        # If template is "skeleton", set author to "Flywheel <support@flywheel.io>"
        if var == "author":
            author_value = get_author()
            if author_value == "Firstname Lastname <email@example.com>":
                value = Prompt.ask(
                    f"Enter your Firstname Lastname <email@example.com> for {var}:"
                )
            elif template == "skeleton":
                value = "Flywheel <support@flywheel.io>"
            else:
                value = author_value
        # Prompt for machine friendly name and human friendly label
        elif var == "gear_name":
            if gear_name and NAME_RE.match(gear_name):
                value = gear_name
            else:
                value = Prompt.ask(
                    "Enter a machine friendly name for your gear (e.g., my-new-gear): "
                )
                while not NAME_RE.match(value):
                    value = Prompt.ask(
                        "Machine friendly name can only contain letters, numbers, and hyphens (e.g., my-new-gear): "
                    )
        elif var == "gear_label":
            if gear_label and LABEL_RE.match(gear_label):
                value = gear_label
            else:
                value = Prompt.ask(
                    "Enter a human friendly label for your gear (e.g., My New Gear): "
                )
                while not LABEL_RE.match(value):
                    value = Prompt.ask(
                        "Human friendly label cannot contain special characters except hyphens (e.g, My New Gear): "
                    )
        # Prompt for gear category and suite using hard-coded lists
        elif var == "gear_category":
            value = questionary.select(
                "Choose a gear category",
                choices=[category for category in categories],
            ).ask()
        elif var == "gear_suite":
            value = questionary.select(
                "Choose a gear suite",
                choices=[suite for suite in suites],
            ).ask()
        elif var == "license":
            value = Prompt.ask("Specify a license:", default="MIT")
        # Prompt for all other variables
        else:
            value = Prompt.ask(f"Enter value for {var}: ")
        template_fields[var] = value
        print(f"{var}: {template_fields[var]}")  ## Debugging

    if template != "gear-building-tutorial-template":
        image = questionary.select(
            "Choose a base Docker image", choices=[image for image in images]
        ).ask()
        rprint("\n")
        if image == "other":
            image = Prompt.ask("Enter a custom base Docker image: ")
        template_fields["image"] = image
        sdk_enabled = questionary.confirm(
            "Enable SDK usage in this gear?", default=False
        ).ask()
        template_fields["sdk_enabled"] = sdk_enabled
        if sdk_enabled:
            sdk_readonly = questionary.confirm(
                "Make SDK read-only in this gear", default=True
            ).ask()
            template_fields["sdk_readonly"] = sdk_readonly

    for key, value in template_fields.items():  ## Debugging
        print(f"{key}: {value}")

    flywheel_template(
        template,
        tmpl_dir,
        directory,
        template_fields,
    )
    rprint(f"Done! Navigate to {directory} to continue developing your new gear.")


def flywheel_template(  # noqa: PLR0913
    gear_template: str,
    tmpl_dir: str,
    directory: Path,
    template_fields: dict,
):
    """Handler for rendering template files."""
    if gear_template == "gear-building-tutorial-template":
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
            "manifest.json": "manifest.json",
            ".dockerignore": ".dockerignore",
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
    gear_package = template_fields["gear_name"].replace("-", "_")
    ctx["gear_package"] = gear_package
    for name, out_file in render_files.items():
        template = env.get_template(name)
        with open(directory / out_file, "w", encoding="utf-8") as fp:
            fp.write(template.render(ctx))

    # Remove .git directory to remove any git history
    if (directory / ".git").exists():
        shutil.rmtree(directory / ".git")

    if gear_template != "gear-building-tutorial-template":
        # # Update manifest.json with SDK API key if enabled
        with open(directory / "manifest.json", "r", encoding="utf-8") as fp:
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
        shutil.move(
            directory / "fw_gear_skeleton", directory / f"fw_gear_{gear_package}"
        )
    shutil.rmtree(tmpl_dir)
    msg = (
        "Successfully initialized template repo, use `git remote add origin "
        "<url>` to link to existing remote repository."
    )
    rprint(green(msg))
