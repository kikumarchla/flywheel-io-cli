"""Tests for job retry."""


def test_retry_succeeds(cli, api):
    api.add_response("/api/jobs/test/retry", {"id": "test1"}, method="POST")
    res = cli.run("job retry test")
    assert res.exit_code == 0
    assert "Job test retried with job id: test1" in res.stdout


def test_retry_forbidden(cli, api):
    api.add_response("/api/jobs/test/retry", status=403, method="POST")
    res = cli.run("job retry test")
    assert res.exit_code == 1
    assert "User does not have permissions" in res.stderr


def test_retry_raises(cli, api):
    api.add_response("/api/jobs/test/retry", status=422, method="POST")
    res = cli.run("job retry test")
    assert res.exit_code == 1
    assert "Unhandled fw_http_client.errors.ClientError" in res.stderr
    assert "422" in res.stderr


def test_retry_already_retried_force(cli, api):
    api.add_response("/api/jobs/test/retry", status=409, method="POST")
    api.add_response(
        "/api/jobs/test",
        {
            "id": "test",
            "attempt": 1,
            "batch": None,
            "compute_provider_id": "",
            "config": {"config": {}, "inputs": {}},
            "destination": {},
            "gear_id": "test",
            "label": "",
            "origin": {"type": "user", "id": "test@flywheel.io"},
            "parents": {},
            "previous_job_id": None,
            "tags": [],
        },
    )
    api.add_response("/api/jobs/add", {"id": "test"}, method="POST")
    res = cli.run("job retry test --force")
    assert res.exit_code == 0
    assert (
        "Job already retried, creating a new job with identical configuration."
    ) in res.stdout
    assert "Job successfully retried with id test" in res.stdout


def test_retry_already_retried_confirm(cli, api):
    api.add_response("/api/jobs/test/retry", status=409, method="POST")
    api.add_response(
        "/api/jobs/test",
        {
            "id": "test",
            "attempt": 1,
            "batch": None,
            "compute_provider_id": "",
            "config": {"config": {}, "inputs": {}},
            "destination": {},
            "gear_id": "test",
            "label": "",
            "origin": {"type": "user", "id": "test@flywheel.io"},
            "parents": {},
            "previous_job_id": None,
            "tags": [],
        },
    )
    api.add_response("/api/jobs/add", {"id": "test"}, method="POST")
    res = cli.run("job retry test", input="yes\n")
    assert res.exit_code == 0
    assert (
        "Job already retried, create a new job with identical configuration?"
    ) in res.stdout
    assert "Job successfully retried with id test" in res.stdout
