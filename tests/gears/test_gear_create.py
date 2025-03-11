import json
import subprocess
import tempfile
from pathlib import Path

import pytest

from fw_cli.commands.gear.create import (
    clean_info,
    clone_template_repo,
    extract_jinja_variables,
    fetch_json_from_local,
    flywheel_template,
    gear_create,
    generate_template_doc,
    get_author,
    get_template_repo_names,
    have_git,
    set_docstring,
)
from fw_cli.exceptions import Error
from fw_cli.styles import cyan, yellow


def test_have_git_true(mocker):
    """
    Test the have_git() function to ensure it correctly checks for the presence of git.
    """
    mock_run_cmd = mocker.patch("fw_cli.commands.gear.create.run_cmd")
    mock_run_cmd.return_value = b"git version 2.30.0\n"

    # Clear the cache before running the test
    have_git.cache_clear()

    result = have_git()

    assert result is True


def test_have_git_false(mocker):
    """
    Test the have_git() function to ensure it returns False when git is not available.
    """
    mock_run_cmd = mocker.patch("fw_cli.commands.gear.create.run_cmd")
    mock_run_cmd.side_effect = FileNotFoundError

    # Clear the cache before running the test
    have_git.cache_clear()

    result = have_git()

    assert result is False


def test_get_author_with_git(mocker):
    """
    Test the get_author() function to ensure it returns the correct author string when git is available.
    """
    mock_shutil = mocker.patch("fw_cli.commands.gear.create.shutil")
    mock_shutil.which.return_value = "/usr/bin/git"

    mock_check_output = mocker.patch("fw_cli.commands.gear.create.sp.check_output")
    mock_check_output.side_effect = [b"Jane Doe\n", b"jane.doe@example.com\n"]

    result = get_author()

    assert result == "Jane Doe <jane.doe@example.com>"


def test_get_author_without_git(mocker):
    """
    Test the get_author() function to ensure it returns the default author string when git is not available.
    """
    mock_shutil = mocker.patch("fw_cli.commands.gear.create.shutil")
    mock_shutil.which.return_value = None

    result = get_author()

    assert result == "Firstname Lastname <email@example.com>"


def test_get_author_git_error(mocker):
    """
    Test the get_author() function to ensure it returns the default author string when there is an error getting the author from git.
    """
    mock_shutil = mocker.patch("fw_cli.commands.gear.create.shutil")
    mock_shutil.which.return_value = "/usr/bin/git"

    mock_check_output = mocker.patch("fw_cli.commands.gear.create.sp.check_output")
    mock_check_output.side_effect = subprocess.CalledProcessError(1, "git")

    result = get_author()

    assert result == "Firstname Lastname <email@example.com>"


def test_fetch_json_from_local_success():
    """
    Test the fetch_json_from_local() function to ensure it correctly fetches and returns the content of manifest.json.
    """
    with tempfile.TemporaryDirectory() as tmpdirname:
        tmpl_dir = Path(tmpdirname)
        manifest_file = tmpl_dir / "manifest.json"

        with open(manifest_file, "w") as f:
            json.dump({"key": "value"}, f)

        result = fetch_json_from_local(tmpl_dir)

        assert result == '{"key": "value"}'


def test_fetch_json_from_local_file_not_found():
    """
    Test the fetch_json_from_local() function to ensure it raises a FileNotFoundError when manifest.json is not found.
    """
    with tempfile.TemporaryDirectory() as tmpdirname:
        tmpl_dir = Path(tmpdirname)

        with pytest.raises(FileNotFoundError, match="manifest.json not found in"):
            fetch_json_from_local(tmpl_dir)


def test_extract_jinja_variables():
    """
    Test the extract_jinja_variables() function to ensure it correctly extracts Jinja variables from a template string.
    """
    template_str = """
    {
        "name": "{{ gear_name }}",
        "label": "{{ gear_label }}",
        "author": "{{ author }}",
        "category": "{{ gear_category }}",
        "suite": "{{ gear_suite }}"
    }
    """
    expected_variables = [
        "gear_name",
        "gear_label",
        "author",
        "gear_category",
        "gear_suite",
    ]

    result = extract_jinja_variables(template_str)

    assert sorted(result) == sorted(expected_variables)


def test_clean_info_with_parentheses():
    """
    Test the clean_info() function to ensure it correctly cleans up the info string with parentheses.
    """
    info_str = "Template Name (description)"
    expected_result = "Template Name"

    result = clean_info(info_str)

    assert result == expected_result


def test_clean_info_without_parentheses():
    """
    Test the clean_info() function to ensure it correctly cleans up the info string without parentheses.
    """
    info_str_no_parentheses = "Template Name"
    expected_result_no_parentheses = "Template Name"

    result_no_parentheses = clean_info(info_str_no_parentheses)

    assert result_no_parentheses == expected_result_no_parentheses


def test_clean_info_with_extra_spaces():
    """
    Test the clean_info() function to ensure it correctly cleans up the info string with extra spaces.
    """
    info_str_with_extra_spaces = "  Template Name (description)  "
    expected_result_with_extra_spaces = "Template Name"

    result_with_extra_spaces = clean_info(info_str_with_extra_spaces)

    assert result_with_extra_spaces == expected_result_with_extra_spaces


def test_get_template_repo_names(mocker):
    """
    Test the get_template_repo_names() function to ensure it correctly retrieves and processes template repository names.
    """
    mock_response = mocker.Mock()
    mock_response.json.return_value = [
        {"name": "Template1", "description": "Description1"},
        {"name": "Template2", "description": "Description2"},
        {"name": "Template3", "description": "Description3"},
    ]
    mock_response.raise_for_status = mocker.Mock()
    mock_requests_get = mocker.patch(
        "fw_cli.commands.gear.create.requests.get", return_value=mock_response
    )

    template_repo_path = "some/path"
    deprecated_templates = ["Template2"]

    result = get_template_repo_names(template_repo_path, deprecated_templates)

    expected_result = {"Template1": "Description1", "Template3": "Description3"}

    assert result == expected_result
    mock_requests_get.assert_called_once_with(
        "https://gitlab.com/api/v4/groups/some%2Fpath/projects"
    )


def test_generate_template_doc(mocker):
    """
    Test the generate_template_doc() function to ensure it correctly generates the template documentation string.
    """
    mock_get_template_repo_names = mocker.patch(
        "fw_cli.commands.gear.create.get_template_repo_names"
    )
    mock_get_template_repo_names.return_value = {
        "Template1": "Description1",
        "Template3": "Description3",
    }

    mock_clean_info = mocker.patch(
        "fw_cli.commands.gear.create.clean_info", side_effect=lambda x: x
    )

    result = generate_template_doc("some/path", ["Template2"])

    expected_result = ["Template1: Description1", "Template3: Description3"]

    assert result == expected_result
    mock_get_template_repo_names.assert_called_once_with("some/path", ["Template2"])
    mock_clean_info.assert_any_call("Description1")
    mock_clean_info.assert_any_call("Description3")


def test_clone_template_repo_success(mocker):
    """
    Test the clone_template_repo() function to ensure it correctly clones the repository when git is available.
    """
    mock_run_cmd = mocker.patch("fw_cli.commands.gear.create.run_cmd")
    mock_run_cmd.return_value = b"Cloning into..."
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)

    proj_path = "some/repo"
    directory = Path("/path/to/destination")
    branch = "main"

    result = clone_template_repo(proj_path, directory, branch)

    expected_tmpl_dir = directory / "templates"
    assert result == expected_tmpl_dir
    mock_run_cmd.assert_any_call(
        [
            "git",
            "clone",
            "--depth",
            "1",
            "--branch",
            branch,
            f"https://gitlab.com/{proj_path}",
            str(expected_tmpl_dir),
        ]
    )
    mock_run_cmd.assert_any_call(
        ["git", "remote", "remove", "origin"], cwd=str(expected_tmpl_dir)
    )


def test_clone_template_repo_no_git(mocker):
    """
    Test the clone_template_repo() function to ensure it raises an exception when git is not available.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=False)

    proj_path = "some/repo"
    directory = Path("/path/to/destination")

    with pytest.raises(
        Error, match="Cannot use this template without `git` installed."
    ):
        clone_template_repo(proj_path, directory)


def test_clone_template_repo_existing_template(mocker):
    """
    Test the clone_template_repo() function to ensure it raises an exception when the destination already contains a template folder.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mocker.patch("fw_cli.commands.gear.create.run_cmd")

    proj_path = "some/repo"

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        tmpl_dir = directory / "templates"
        tmpl_dir.mkdir(parents=True, exist_ok=True)

        with pytest.raises(
            Error, match=f"Destination {directory} already contains template folder."
        ):
            clone_template_repo(proj_path, directory)


def test_clone_template_repo_default_branch(mocker):
    """
    Test the clone_template_repo() function to ensure it uses the default branch when no branch is specified.
    """
    mock_run_cmd = mocker.patch("fw_cli.commands.gear.create.run_cmd")
    mock_run_cmd.return_value = b"Cloning into..."
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)

    proj_path = "some/repo"
    directory = Path("/path/to/destination")

    result = clone_template_repo(proj_path, directory)

    expected_tmpl_dir = directory / "templates"
    assert result == expected_tmpl_dir
    mock_run_cmd.assert_any_call(
        [
            "git",
            "clone",
            "--depth",
            "1",
            "--branch",
            "mustache-format",
            f"https://gitlab.com/{proj_path}",
            str(expected_tmpl_dir),
        ]
    )
    mock_run_cmd.assert_any_call(
        ["git", "remote", "remove", "origin"], cwd=str(expected_tmpl_dir)
    )


def test_clone_template_repo_clone_error(mocker):
    """
    Test the clone_template_repo() function to ensure it raises an exception when there is an error cloning the repository.
    """
    mock_run_cmd = mocker.patch("fw_cli.commands.gear.create.run_cmd")
    mock_run_cmd.side_effect = subprocess.CalledProcessError(1, "git")
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)

    proj_path = "some/repo"
    directory = Path("/path/to/destination")

    with pytest.raises(Error, match="Could not clone repository:"):
        clone_template_repo(proj_path, directory)


def test_set_docstring(mocker):
    """
    Test the set_docstring() decorator to ensure it correctly sets the docstring of a function.
    """
    mock_generate_template_doc = mocker.patch(
        "fw_cli.commands.gear.create.generate_template_doc"
    )
    mock_generate_template_doc.return_value = [
        "Template1: Description1",
        "Template3: Description3",
    ]

    @set_docstring
    def dummy_function():
        pass

    expected_docstring = f"""
    Create a new gear for development.

    Create a new gear in the specified directory using the specified template
    and provided information.

    Available templates:
    {mock_generate_template_doc.return_value}
    """

    assert dummy_function.__doc__.strip() == expected_docstring.strip()


def test_gear_create_no_git(mocker):
    """
    Test the gear_create() function to ensure it raises an exception when git is not available.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=False)
    mocker.patch("fw_cli.commands.gear.create.rprint")

    with pytest.raises(
        Error, match="Cannot use this template without `git` installed."
    ):
        gear_create()


def test_gear_create_existing_manifest(mocker):
    """
    Test the gear_create() function to ensure it exits when a manifest.json already exists in the directory.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_rprint = mocker.patch("fw_cli.commands.gear.create.rprint")
    mock_get_template_repo_names = mocker.patch(
        "fw_cli.commands.gear.create.get_template_repo_names"
    )
    mock_get_template_repo_names.return_value = {}

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        manifest_file = directory / "manifest.json"
        manifest_file.touch()

        gear_create(directory=directory)

        mock_rprint.assert_called_with(
            yellow(f"Manifest already exists in {directory}.  Exiting.")
        )


def test_gear_create_author_default(mocker):
    """
    Test the gear_create() function to ensure it prompts for author when the default author is returned.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Firstname Lastname <email@example.com>"
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = ["Jane Doe <jane.doe@example.com>"]

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["gear_name", "author"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(
            template="gear-building-tutorial-template",
            directory=directory,
            gear_name="my-new-gear",
        )

    mock_prompt.assert_has_calls(
        [mocker.call("Enter your Firstname Lastname <email@example.com> for author:")]
    )

    assert captured_template_fields["author"] == "Jane Doe <jane.doe@example.com>"


def test_gear_create_author_skeleton(mocker):
    """
    Test the gear_create() function to ensure it sets the author to Flywheel support for skeleton template.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = ["Flywheel <support@flywheel.io>"]

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["gear_name", "author"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(template="skeleton", directory=directory, gear_name="my-new-gear")

    # Verify that the author field in captured_template_fields is set to "Flywheel <support@flywheel.io>"
    assert captured_template_fields["author"] == "Flywheel <support@flywheel.io>"


def test_gear_create_author_git(mocker):
    """
    Test the gear_create() function to ensure it uses the git author when available.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["gear_name", "author"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Mock the Prompt.ask method to avoid reading from stdin
    mocker.patch("fw_cli.commands.gear.create.Prompt.ask")

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(
            template="gear-building-tutorial-template",
            directory=directory,
            gear_name="my-new-gear",
        )

    assert captured_template_fields["author"] == "Jane Doe <jane.doe@example.com>"


def test_gear_create_gear_name_provided(mocker):
    """
    Test the gear_create() function to ensure it uses the provided gear_name when it matches the required pattern.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["gear_name", "author"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Mock the Prompt.ask method to avoid reading from stdin
    mocker.patch("fw_cli.commands.gear.create.Prompt.ask")

    # Mock the NAME_RE object to return a mock pattern with a mock match method
    mock_name_re = mocker.patch("fw_cli.commands.gear.create.NAME_RE")
    mock_name_re.match.return_value = True

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(
            template="gear-building-tutorial-template",
            directory=directory,
            gear_name="my-new-gear",
        )

    # Verify that the gear_name field in captured_template_fields is set to "my-new-gear"
    assert captured_template_fields["gear_name"] == "my-new-gear"


def test_gear_create_gear_name_prompted(mocker):
    """
    Test the gear_create() function to ensure it prompts for gear_name when not provided and matches the required pattern.
    """
    # Mock the necessary functions and methods
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = ["my-new-gear"]

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["gear_name", "author"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Mock the NAME_RE object to return a mock pattern with a mock match method
    mock_name_re = mocker.patch("fw_cli.commands.gear.create.NAME_RE")
    mock_name_re.match.side_effect = lambda x: x == "my-new-gear"

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    # Call gear_create without the gear_name argument
    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(template="gear-building-tutorial-template", directory=directory)

    # Assert that the user is prompted to enter a machine-friendly name for the gear
    mock_prompt.assert_any_call(
        "Enter a machine friendly name for your gear (e.g., my-new-gear): "
    )

    # Verify that the gear_name field in captured_template_fields is set to "my-new-gear"
    assert captured_template_fields["gear_name"] == "my-new-gear"


def test_gear_create_gear_name_invalid(mocker):
    """
    Test the gear_create() function to ensure it prompts again for gear_name when the provided gear_name does not match the required pattern.
    """
    # Mock the necessary functions and methods
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = ["invalid gear name!", "my-new-gear"]

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["gear_name", "author"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Mock the NAME_RE object to return a mock pattern with a mock match method
    mock_name_re = mocker.patch("fw_cli.commands.gear.create.NAME_RE")
    mock_name_re.match.side_effect = [False, False, True]

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    # Call gear_create without the gear_name argument
    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(template="gear-building-tutorial-template", directory=directory)

    # Assert that the user is prompted to enter a machine-friendly name for the gear
    mock_prompt.assert_any_call(
        "Enter a machine friendly name for your gear (e.g., my-new-gear): "
    )
    mock_prompt.assert_any_call(
        "Machine friendly name can only contain letters, numbers, and hyphens (e.g., my-new-gear): "
    )

    # Verify that the gear_name field in captured_template_fields is set to "my-new-gear"
    assert captured_template_fields["gear_name"] == "my-new-gear"


def test_gear_create_gear_label_provided(mocker):
    """
    Test the gear_create() function to ensure it uses the provided gear_name when it matches the required pattern.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["gear_name", "gear_label", "author"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Mock the Prompt.ask method to avoid reading from stdin
    mocker.patch("fw_cli.commands.gear.create.Prompt.ask")

    # Mock the NAME_RE object to return a mock pattern with a mock match method
    mock_name_re = mocker.patch("fw_cli.commands.gear.create.NAME_RE")
    mock_name_re.match.return_value = True

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(
            template="gear-building-tutorial-template",
            directory=directory,
            gear_name="my-new-gear",
            gear_label="My-New-Gear",
        )

    # Verify that the gear_name field in captured_template_fields is set to "my-new-gear"
    assert captured_template_fields["gear_label"] == "My-New-Gear"


def test_gear_create_gear_label_prompted(mocker):
    """
    Test the gear_create() function to ensure it prompts for gear_label when not provided and matches the required pattern.
    """
    # Mock the necessary functions and methods
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = ["My-New-Gear"]

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["gear_name", "gear_label", "author"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Mock the LABEL_RE object to return a mock pattern with a mock match method
    mock_label_re = mocker.patch("fw_cli.commands.gear.create.LABEL_RE")
    mock_label_re.match.side_effect = lambda x: x == "My-New-Gear"

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    # Call gear_create without the gear_name argument
    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(
            template="gear-building-tutorial-template",
            directory=directory,
            gear_name="my-new-gear",
        )

    # Assert that the user is prompted to enter a machine-friendly label for the gear
    mock_prompt.assert_any_call(
        "Enter a human friendly label for your gear (e.g., My New Gear): "
    )

    # Verify that the gear_label field in captured_template_fields is set to "My-New-Gear"
    assert captured_template_fields["gear_label"] == "My-New-Gear"


def test_gear_create_gear_label_invalid(mocker):
    """
    Test the gear_create() function to ensure it prompts again for gear_label when the provided gear_label does not match the required pattern.
    """
    # Mock the necessary functions and methods
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = ["Invalid Gear Label!", "My-New-Gear"]

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["gear_name", "gear_label", "author"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Mock the LABEL_RE object to return a mock pattern with a mock match method
    mock_label_re = mocker.patch("fw_cli.commands.gear.create.LABEL_RE")
    mock_label_re.match.side_effect = [False, False, True]

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    # Call gear_create without the gear_name argument
    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(
            template="gear-building-tutorial-template",
            directory=directory,
            gear_name="my-new-gear",
        )

    # Assert that the user is prompted to enter a machine-friendly name for the gear
    mock_prompt.assert_any_call(
        "Enter a human friendly label for your gear (e.g., My New Gear): "
    )
    mock_prompt.assert_any_call(
        "Human friendly label cannot contain special characters except hyphens (e.g, My New Gear): "
    )

    # Verify that the gear_label field in captured_template_fields is set to "My-New-Gear"
    assert captured_template_fields["gear_label"] == "My-New-Gear"


def test_gear_create_generic_variable(mocker):
    """
    Test the gear_create() function to ensure it prompts for a generic variable that isn't a special case.
    """
    # Mock the necessary functions and methods
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = ["generic_value"]

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables",
        return_value=["generic_var"],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        return_value=mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Mock the NAME_RE and LABEL_RE objects to return a mock pattern with a mock match method
    mock_name_re = mocker.patch("fw_cli.commands.gear.create.NAME_RE")
    mock_name_re.match.return_value = True
    mock_label_re = mocker.patch("fw_cli.commands.gear.create.LABEL_RE")
    mock_label_re.match.return_value = True

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    # Call gear_create without the gear_name argument
    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(template="gear-building-tutorial-template", directory=directory)

    # Assert that the user is prompted to enter a value for the generic variable
    mock_prompt.assert_any_call("Enter value for generic_var: ")

    # Verify that the generic_var field in captured_template_fields is set to "generic_value"
    assert captured_template_fields["generic_var"] == "generic_value"


def test_gear_create_custom_docker_image(mocker):
    """
    Test the gear_create() function to ensure it prompts for a custom base Docker image when "other" is chosen.
    """
    # Mock the necessary functions and methods
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Jane Doe <jane.doe@example.com>"
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = ["docker/custom-docker-image"]

    mocker.patch("fw_cli.commands.gear.create.clone_template_repo")
    mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local",
        return_value={"key": "value"},
    )
    mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables", return_value=["author"]
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.select",
        side_effect=[
            mocker.Mock(ask=mocker.Mock(return_value="other")),
            mocker.Mock(ask=mocker.Mock(return_value="python:3.12-slim")),
        ],
    )
    mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm",
        return_value=mocker.Mock(ask=mocker.Mock(return_value=True)),
    )

    # Mock the NAME_RE and LABEL_RE objects to return a mock pattern with a mock match method
    mock_name_re = mocker.patch("fw_cli.commands.gear.create.NAME_RE")
    mock_name_re.match.return_value = True
    mock_label_re = mocker.patch("fw_cli.commands.gear.create.LABEL_RE")
    mock_label_re.match.return_value = True

    # Capture the template_fields passed to flywheel_template
    captured_template_fields = {}

    def mock_flywheel_template(template, tmpl_dir, directory, template_fields):
        captured_template_fields.update(template_fields)

    mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template",
        side_effect=mock_flywheel_template,
    )

    # Call gear_create without the gear_name argument
    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(template="skeleton", directory=directory)

    # Assert that the user is prompted to enter a custom base Docker image
    mock_prompt.assert_any_call("Enter a custom base Docker image: ")

    # Verify that the image field in captured_template_fields is set to "custom-docker-image"
    assert captured_template_fields["image"] == "docker/custom-docker-image"


def test_gear_create_unknown_template(mocker):
    """
    Test the gear_create() function to ensure it prompts the user to choose a template when an unknown template is provided.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_rprint = mocker.patch("fw_cli.commands.gear.create.rprint")
    mock_get_template_repo_names = mocker.patch(
        "fw_cli.commands.gear.create.get_template_repo_names"
    )
    mock_get_template_repo_names.return_value = {"Template1": "Description1"}

    mock_questionary_select = mocker.patch(
        "fw_cli.commands.gear.create.questionary.select"
    )
    mock_questionary_select.side_effect = [
        mocker.Mock(
            ask=mocker.Mock(return_value="Template1: Description1")
        ),  # Choose a gear template
        mocker.Mock(ask=mocker.Mock(return_value="analysis")),  # Choose a gear category
        mocker.Mock(ask=mocker.Mock(return_value="conversion")),  # Choose a gear suite
        mocker.Mock(
            ask=mocker.Mock(return_value="python:3.12-slim")
        ),  # Choose a base Docker image
    ]

    mocker.patch("pathlib.Path.exists", return_value=False)
    mocker.patch(
        "fw_cli.commands.gear.create.template_repo_branches",
        {"Template1": "mustache-format"},
    )
    mock_run_cmd = mocker.patch("fw_cli.commands.gear.create.run_cmd")
    mock_fetch_json_from_local = mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local"
    )
    mock_fetch_json_from_local.return_value = {"key": "value"}
    mock_extract_jinja_variables = mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables"
    )
    mock_extract_jinja_variables.return_value = [
        "gear_name",
        "gear_label",
        "author",
        "gear_category",
        "gear_suite",
        "license",
    ]
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = [
        "my-new-gear",  # gear_name
        "My New Gear",  # gear_label
        "Firstname Lastname <email@example.com>",  # author
        "MIT",  # license
    ]
    mock_questionary_confirm = mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm"
    )
    mock_questionary_confirm.side_effect = [
        mocker.Mock(ask=mocker.Mock(return_value=True)),  # sdk_enabled
        mocker.Mock(ask=mocker.Mock(return_value=True)),  # sdk_readonly
    ]
    mocker.patch("fw_cli.commands.gear.create.flywheel_template")
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Firstname Lastname <email@example.com>"
    mock_name_re = mocker.patch("fw_cli.commands.gear.create.NAME_RE")
    mock_name_re.match.return_value = True
    mock_label_re = mocker.patch("fw_cli.commands.gear.create.LABEL_RE")
    mock_label_re.match.return_value = True

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(template="UnknownTemplate", directory=directory)

    mock_rprint.assert_any_call(
        yellow("Unknown template UnknownTemplate, please choose one of ['Template1']")
    )
    mock_questionary_select.assert_any_call(
        "Choose a gear template", choices=["Template1: Description1"]
    )
    mock_questionary_select.assert_any_call(
        "Choose a gear category",
        choices=["analysis", "utility", "converter", "classifier", "qa"],
    )
    mock_questionary_select.assert_any_call(
        "Choose a gear suite",
        choices=[
            "conversion",
            "curation",
            "quality assurance",
            "utility",
            "export",
            "report",
            "image processing",
            "other",
        ],
    )
    mock_questionary_select.assert_any_call(
        "Choose a base Docker image",
        choices=[
            "python:3.12-slim",
            "flywheel/python:3.12-alpine",
            "flywheel/python:3.12-debian",
            "ubuntu:latest",
            "neurodebian:latest",
            "other",
        ],
    )
    mock_run_cmd.assert_any_call(
        [
            "git",
            "clone",
            "--depth",
            "1",
            "--branch",
            "mustache-format",
            "https://gitlab.com/flywheel-io/scientific-solutions/gears/templates/Template1.git",
            str(directory / "templates"),
        ]
    )
    mock_run_cmd.assert_any_call(
        ["git", "remote", "remove", "origin"], cwd=str(directory / "templates")
    )
    mock_questionary_confirm.assert_any_call(
        "Enable SDK usage in this gear?", default=False
    )
    mock_questionary_confirm.assert_any_call(
        "Make SDK read-only in this gear", default=True
    )


def test_gear_create_valid_template(mocker):
    """
    Test the gear_create() function to ensure it uses the provided template when it is valid.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_rprint = mocker.patch("fw_cli.commands.gear.create.rprint")
    mock_get_template_repo_names = mocker.patch(
        "fw_cli.commands.gear.create.get_template_repo_names"
    )
    mock_get_template_repo_names.return_value = {"Template1": "Description1"}
    mock_questionary_select = mocker.patch(
        "fw_cli.commands.gear.create.questionary.select"
    )
    mock_questionary_select.side_effect = [
        mocker.Mock(ask=mocker.Mock(return_value="analysis")),  # Choose a gear category
        mocker.Mock(ask=mocker.Mock(return_value="conversion")),  # Choose a gear suite
        mocker.Mock(
            ask=mocker.Mock(return_value="python:3.12-slim")
        ),  # Choose a base Docker image
    ]
    mocker.patch("pathlib.Path.exists", return_value=False)
    mocker.patch(
        "fw_cli.commands.gear.create.template_repo_branches",
        {"Template1": "mustache-format"},
    )
    mock_run_cmd = mocker.patch("fw_cli.commands.gear.create.run_cmd")
    mock_fetch_json_from_local = mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local"
    )
    mock_fetch_json_from_local.return_value = {"key": "value"}
    mock_extract_jinja_variables = mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables"
    )
    mock_extract_jinja_variables.return_value = [
        "gear_name",
        "gear_label",
        "author",
        "gear_category",
        "gear_suite",
        "license",
    ]
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = [
        "my-new-gear",  # gear_name
        "My New Gear",  # gear_label
        "Firstname Lastname <email@example.com>",  # author
        "MIT",  # license
    ]
    mock_questionary_confirm = mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm"
    )
    mock_questionary_confirm.side_effect = [
        mocker.Mock(ask=mocker.Mock(return_value=True)),  # sdk_enabled
        mocker.Mock(ask=mocker.Mock(return_value=True)),  # sdk_readonly
    ]
    mock_flywheel_template = mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template"
    )
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Firstname Lastname <email@example.com>"
    mock_name_re = mocker.patch("fw_cli.commands.gear.create.NAME_RE")
    mock_name_re.match.return_value = True
    mock_label_re = mocker.patch("fw_cli.commands.gear.create.LABEL_RE")
    mock_label_re.match.return_value = True

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(template="Template1", directory=directory)

    mock_rprint.assert_any_call(cyan("Using template: Template1"))
    mock_questionary_select.assert_any_call(
        "Choose a gear category",
        choices=["analysis", "utility", "converter", "classifier", "qa"],
    )
    mock_questionary_select.assert_any_call(
        "Choose a gear suite",
        choices=[
            "conversion",
            "curation",
            "quality assurance",
            "utility",
            "export",
            "report",
            "image processing",
            "other",
        ],
    )
    mock_questionary_select.assert_any_call(
        "Choose a base Docker image",
        choices=[
            "python:3.12-slim",
            "flywheel/python:3.12-alpine",
            "flywheel/python:3.12-debian",
            "ubuntu:latest",
            "neurodebian:latest",
            "other",
        ],
    )
    mock_run_cmd.assert_any_call(
        [
            "git",
            "clone",
            "--depth",
            "1",
            "--branch",
            "mustache-format",
            "https://gitlab.com/flywheel-io/scientific-solutions/gears/templates/Template1.git",
            str(directory / "templates"),
        ]
    )
    mock_run_cmd.assert_any_call(
        ["git", "remote", "remove", "origin"], cwd=str(directory / "templates")
    )
    mock_questionary_confirm.assert_any_call(
        "Enable SDK usage in this gear?", default=False
    )
    mock_questionary_confirm.assert_any_call(
        "Make SDK read-only in this gear", default=True
    )
    mock_flywheel_template.assert_called_once()


def test_gear_create_with_cli_options(mocker):
    """
    Test the gear_create() function to ensure it uses the provided CLI options.
    """
    mocker.patch("fw_cli.commands.gear.create.have_git", return_value=True)
    mock_rprint = mocker.patch("fw_cli.commands.gear.create.rprint")
    mock_get_template_repo_names = mocker.patch(
        "fw_cli.commands.gear.create.get_template_repo_names"
    )
    mock_get_template_repo_names.return_value = {"Template1": "Description1"}
    mock_questionary_select = mocker.patch(
        "fw_cli.commands.gear.create.questionary.select"
    )
    mock_questionary_select.side_effect = [
        mocker.Mock(ask=mocker.Mock(return_value="analysis")),  # Choose a gear category
        mocker.Mock(ask=mocker.Mock(return_value="conversion")),  # Choose a gear suite
        mocker.Mock(
            ask=mocker.Mock(return_value="python:3.12-slim")
        ),  # Choose a base Docker image
    ]
    mocker.patch("pathlib.Path.exists", return_value=False)
    mocker.patch(
        "fw_cli.commands.gear.create.template_repo_branches",
        {"Template1": "mustache-format"},
    )
    mock_run_cmd = mocker.patch("fw_cli.commands.gear.create.run_cmd")
    mock_fetch_json_from_local = mocker.patch(
        "fw_cli.commands.gear.create.fetch_json_from_local"
    )
    mock_fetch_json_from_local.return_value = {"key": "value"}
    mock_extract_jinja_variables = mocker.patch(
        "fw_cli.commands.gear.create.extract_jinja_variables"
    )
    mock_extract_jinja_variables.return_value = [
        "gear_name",
        "gear_label",
        "author",
        "gear_category",
        "gear_suite",
        "license",
    ]
    mock_prompt = mocker.patch("fw_cli.commands.gear.create.Prompt.ask")
    mock_prompt.side_effect = [
        "Firstname Lastname <email@example.com>",  # author
        "MIT",  # license
    ]
    mock_questionary_confirm = mocker.patch(
        "fw_cli.commands.gear.create.questionary.confirm"
    )
    mock_questionary_confirm.side_effect = [
        mocker.Mock(ask=mocker.Mock(return_value=True)),  # sdk_enabled
        mocker.Mock(ask=mocker.Mock(return_value=True)),  # sdk_readonly
    ]
    mock_flywheel_template = mocker.patch(
        "fw_cli.commands.gear.create.flywheel_template"
    )
    mock_get_author = mocker.patch("fw_cli.commands.gear.create.get_author")
    mock_get_author.return_value = "Firstname Lastname <email@example.com>"
    mock_name_re = mocker.patch("fw_cli.commands.gear.create.NAME_RE")
    mock_name_re.match.return_value = True
    mock_label_re = mocker.patch("fw_cli.commands.gear.create.LABEL_RE")
    mock_label_re.match.return_value = True

    with tempfile.TemporaryDirectory() as tmpdirname:
        directory = Path(tmpdirname)
        gear_create(
            directory=directory,
            template="Template1",
            gear_label="My New Gear",
            gear_name="my-new-gear",
        )

    mock_rprint.assert_any_call(cyan("Using template: Template1"))
    mock_questionary_select.assert_any_call(
        "Choose a gear category",
        choices=["analysis", "utility", "converter", "classifier", "qa"],
    )
    mock_questionary_select.assert_any_call(
        "Choose a gear suite",
        choices=[
            "conversion",
            "curation",
            "quality assurance",
            "utility",
            "export",
            "report",
            "image processing",
            "other",
        ],
    )
    mock_questionary_select.assert_any_call(
        "Choose a base Docker image",
        choices=[
            "python:3.12-slim",
            "flywheel/python:3.12-alpine",
            "flywheel/python:3.12-debian",
            "ubuntu:latest",
            "neurodebian:latest",
            "other",
        ],
    )
    mock_run_cmd.assert_any_call(
        [
            "git",
            "clone",
            "--depth",
            "1",
            "--branch",
            "mustache-format",
            "https://gitlab.com/flywheel-io/scientific-solutions/gears/templates/Template1.git",
            str(directory / "templates"),
        ]
    )
    mock_run_cmd.assert_any_call(
        ["git", "remote", "remove", "origin"], cwd=str(directory / "templates")
    )
    mock_questionary_confirm.assert_any_call(
        "Enable SDK usage in this gear?", default=False
    )
    mock_questionary_confirm.assert_any_call(
        "Make SDK read-only in this gear", default=True
    )
    mock_flywheel_template.assert_called_once()


def test_flywheel_template_render_files_basic_tutorial(mocker):
    """
    Test the flywheel_template() function to ensure it correctly renders the template files for gear-building-tutorial-template.
    """
    mock_env = mocker.patch("fw_cli.commands.gear.create.Environment")
    mock_env.return_value.get_template.return_value.render.return_value = (
        "rendered content"
    )
    mocker.patch("shutil.move")
    mock_shutil_rmtree = mocker.patch("shutil.rmtree")
    mock_open = mocker.patch("builtins.open", mocker.mock_open())
    mocker.patch("json.load")
    mocker.patch("json.dump")

    gear_template = "gear-building-tutorial-template"
    template_fields = {
        "gear_name": "my-new-gear",
        "sdk_enabled": True,
        "sdk_readonly": True,
    }

    with tempfile.TemporaryDirectory() as tmpdirname:
        tmpl_dir = Path(tmpdirname)
        directory = Path(tmpdirname) / "destination"
        directory.mkdir()

        # Create the necessary files in the temporary directory
        (tmpl_dir / "README.md").touch()
        (tmpl_dir / "manifest.json").touch()

        flywheel_template(gear_template, tmpl_dir, directory, template_fields)

        mock_env.return_value.get_template.assert_any_call("README.md")
        mock_env.return_value.get_template.assert_any_call("manifest.json")
        mock_open.assert_any_call(directory / "README.md", "w", encoding="utf-8")
        mock_open.assert_any_call(directory / "manifest.json", "w", encoding="utf-8")
        mock_shutil_rmtree.assert_called_once_with(tmpl_dir)


def test_flywheel_template_render_files_skeleton(mocker):
    """
    Test the flywheel_template() function to ensure it correctly renders the template files for skeleton.
    """
    mock_env = mocker.patch("fw_cli.commands.gear.create.Environment")
    mock_env.return_value.get_template.return_value.render.return_value = (
        "rendered content"
    )
    mocker.patch("shutil.move")
    mock_shutil_rmtree = mocker.patch("shutil.rmtree")
    mock_open = mocker.patch("builtins.open", mocker.mock_open())
    mocker.patch("json.load")
    mocker.patch("json.dump")

    gear_template = "skeleton"
    template_fields = {
        "gear_name": "my-new-gear",
        "sdk_enabled": True,
        "sdk_readonly": True,
    }

    with tempfile.TemporaryDirectory() as tmpdirname:
        tmpl_dir = Path(tmpdirname)
        directory = Path(tmpdirname) / "destination"
        directory.mkdir()

        # Create the necessary files in the temporary directory
        (tmpl_dir / "README.md").touch()
        (tmpl_dir / "manifest.json").touch()
        (tmpl_dir / "Dockerfile").touch()
        (tmpl_dir / "pyproject.toml").touch()
        (tmpl_dir / ".dockerignore").touch()
        (tmpl_dir / "run.py.j2").touch()

        flywheel_template(gear_template, tmpl_dir, directory, template_fields)

        mock_env.return_value.get_template.assert_any_call("README.md")
        mock_env.return_value.get_template.assert_any_call("manifest.json")
        mock_env.return_value.get_template.assert_any_call("pyproject.toml")
        mock_env.return_value.get_template.assert_any_call("run.py.j2")
        mock_env.return_value.get_template.assert_any_call("Dockerfile")
        mock_env.return_value.get_template.assert_any_call(".dockerignore")

        mock_open.assert_any_call(directory / "README.md", "w", encoding="utf-8")
        mock_open.assert_any_call(directory / "manifest.json", "w", encoding="utf-8")
        mock_open.assert_any_call(directory / "pyproject.toml", "w", encoding="utf-8")
        mock_open.assert_any_call(directory / "run.py", "w", encoding="utf-8")
        mock_open.assert_any_call(directory / "Dockerfile", "w", encoding="utf-8")
        mock_open.assert_any_call(directory / ".dockerignore", "w", encoding="utf-8")

        mock_shutil_rmtree.assert_called_once_with(tmpl_dir)


def test_flywheel_template_remove_git_history(mocker):
    """
    Test the flywheel_template() function to ensure it removes the .git directory.
    """
    mock_shutil_rmtree = mocker.patch("shutil.rmtree")
    mock_env = mocker.patch("fw_cli.commands.gear.create.Environment")
    mock_env.return_value.get_template.return_value.render.return_value = (
        "rendered content"
    )
    mocker.patch("builtins.open", mocker.mock_open())
    mocker.patch("json.load")
    mocker.patch("json.dump")

    gear_template = "gear-building-tutorial-template"
    template_fields = {
        "gear_name": "my-new-gear",
        "sdk_enabled": True,
        "sdk_readonly": True,
    }

    with tempfile.TemporaryDirectory() as tmpdirname:
        tmpl_dir = Path(tmpdirname) / "templates"
        tmpl_dir.mkdir()
        directory = Path(tmpdirname) / "destination"
        directory.mkdir()

        (directory / ".git").mkdir(parents=True, exist_ok=True)

        flywheel_template(gear_template, tmpl_dir, directory, template_fields)

        mock_shutil_rmtree.assert_any_call(directory / ".git")
        mock_shutil_rmtree.assert_any_call(tmpl_dir)


def test_flywheel_template_update_manifest_with_sdk_enabled(mocker):
    """
    Test the flywheel_template() function to ensure it correctly renders the template files for skeleton.
    """
    mock_env = mocker.patch("fw_cli.commands.gear.create.Environment")
    mock_env.return_value.get_template.return_value.render.return_value = (
        "rendered content"
    )
    mocker.patch("shutil.move")
    mocker.patch("shutil.rmtree")
    mock_open = mocker.patch("builtins.open", mocker.mock_open())
    mock_json_load = mocker.patch("json.load")
    mock_json_dump = mocker.patch("json.dump")

    gear_template = "skeleton"
    template_fields = {
        "gear_name": "my-new-gear",
        "sdk_enabled": True,
        "sdk_readonly": True,
    }

    manifest_data = {"inputs": {}}
    mock_json_load.return_value = manifest_data

    expected_api = {
        "api-key": {
            "base": "api-key",
            "read-only": template_fields["sdk_readonly"],
        }
    }

    with tempfile.TemporaryDirectory() as tmpdirname:
        tmpl_dir = Path(tmpdirname)
        directory = Path(tmpdirname) / "destination"
        directory.mkdir()

        # Create the necessary files in the temporary directory
        (tmpl_dir / "README.md").touch()
        (tmpl_dir / "manifest.json").touch()
        (tmpl_dir / "Dockerfile").touch()
        (tmpl_dir / "pyproject.toml").touch()
        (tmpl_dir / ".dockerignore").touch()
        (tmpl_dir / "run.py.j2").touch()

        flywheel_template(gear_template, tmpl_dir, directory, template_fields)

        # Check if mock_open is called twice with the specified arguments
        mock_open.assert_has_calls(
            [
                mocker.call(directory / "manifest.json", "r", encoding="utf-8"),
                mocker.call(directory / "manifest.json", "w", encoding="utf-8"),
                mocker.call(directory / "manifest.json", "w", encoding="utf-8"),
            ],
            any_order=True,
        )

        mock_json_load.assert_called_once()
        mock_json_dump.assert_called_once()

        # Verify the api_key dictionary in the manifest_data
        assert manifest_data["inputs"]["api-key"] == expected_api["api-key"]


def test_flywheel_template_rename_skeleton_directory(mocker):
    """
    Test the flywheel_template() function to ensure it renames the gear skeleton directory to the gear package name.
    """
    mock_shutil_rmtree = mocker.patch("shutil.rmtree")
    mock_env = mocker.patch("fw_cli.commands.gear.create.Environment")
    mock_env.return_value.get_template.return_value.render.return_value = (
        "rendered content"
    )
    mock_shutil_move = mocker.patch("shutil.move")
    mocker.patch("builtins.open", mocker.mock_open())
    mocker.patch("json.load")
    mocker.patch("json.dump")

    gear_template = "skeleton"
    template_fields = {
        "gear_name": "my-new-gear",
        "sdk_enabled": False,
        "sdk_readonly": False,
    }

    with tempfile.TemporaryDirectory() as tmpdirname:
        tmpl_dir = Path(tmpdirname) / "templates"
        tmpl_dir.mkdir()
        directory = Path(tmpdirname) / "destination"
        directory.mkdir()

        (directory / "fw_gear_skeleton").mkdir(parents=True, exist_ok=True)

        flywheel_template(gear_template, tmpl_dir, directory, template_fields)

        gear_package = template_fields["gear_name"].replace("-", "_")
        mock_shutil_move.assert_any_call(
            directory / "fw_gear_skeleton", directory / f"fw_gear_{gear_package}"
        )
        mock_shutil_rmtree.assert_called_once_with(tmpl_dir)
