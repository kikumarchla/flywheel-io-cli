import pytest


def test_gear_enable_disable_not_admin(cli):
    res = cli.run("gear enable asdf")
    assert res.exit_code == 1
    assert "Must be site admin" in res.stderr


@pytest.mark.parametrize(
    "func, confirm, out",
    [
        ("enable", "0", "Success!"),
        ("disable", "0,1", "Success!"),
        ("enable", "\n", "Exiting"),
        ("disable", "\n", "Exiting"),
    ],
)
def test_gear_enable_disable_general(cli_admin, api, func, confirm, out, gear_response):
    api.add_response("/api/gears", gear_response([("test", True)]))
    api.add_response(
        "/api/gears/60b1390b3f46316f94f2f34a",
        gear_response([("60b1390b3f46316f94f2f34a", True)])[0],
    )
    api.add_response(f"/api/gears/test/{func}", method="POST", status=200)
    api.add_response(
        "/api/gears/test/60b1390b3f46316f94f2f34a", method="POST", status=200
    )
    res = cli_admin.run(
        f"gear {func} test-gear 60b1390b3f46316f94f2f34a test1-gear:0.2.0",
        input=confirm,
    )
    assert api.requests[1]["params"]["filter"] == (
        "gear.name=test1-gear,gear.version=0.2.0"
    )
    assert res.exit_code == 0
    assert out in res.stdout


def test_gear_availability_force(cli_admin, api, gear_response):
    api.add_response(
        "/api/gears/60b1390b3f46316f94f2f34a",
        gear_response([("60b1390b3f46316f94f2f34a", True)])[0],
    )
    api.add_response(
        "/api/gears/60b1390b3f46316f94f2f34a/enable", method="POST", status=200
    )
    res = cli_admin.run(
        "gear enable -f 60b1390b3f46316f94f2f34a",
    )
    assert res.exit_code == 0
    assert "Success!" in res.stdout


def test_gear_availability_force_nothing(cli_admin, api):
    api.add_response("/api/gears", [])
    res = cli_admin.run(
        "gear enable -f test",
    )
    assert res.exit_code == 0
    assert "Nothing to do. Exiting" in res.stdout


def test_gear_enable_disable_cant_get_gears(cli_admin, api):
    api.add_response("/api/gears", status=403)
    res = cli_admin.run("gear enable test-gear", input="y")
    assert res.exit_code == 1
    assert "Could not get list of gears" in res.stderr


@pytest.mark.parametrize(
    "func, disabled, e, out",
    [
        # Only fails when it tries to enable/disable.  If gear is
        #   Already in the state the function tries to get it into
        #   It will skip the POST and succeed.
        ("enable", True, 1, "Could not enable"),
        ("disable", True, 0, "Success"),
        ("enable", False, 0, "Success"),
        ("disable", False, 1, "Could not disable"),
    ],
)
def test_gear_enable_disable_cant_enable_disable(
    cli_admin, api, func, out, e, disabled, gear_response
):
    api.add_response("/api/gears", gear_response([("test", disabled)]))
    api.add_response(f"/api/gears/test/{func}", method="POST", status=400)
    res = cli_admin.run(f"gear {func} test-gear", input="0")
    assert res.exit_code == e
    assert out in res.stderr if e else out in res.stdout


@pytest.mark.parametrize(
    "func, disabled, to_handle, exp",
    [
        ("enable", True, "0,1", 1),
        ("enable", True, "0", 0),
        ("disable", False, "0-2", 1),
        ("disable", False, "0", 0),
    ],
)
def test_gear_enable_disable_multiple(
    cli_admin, api, func, disabled, to_handle, exp, gear_response
):
    api.add_response(
        "/api/gears", gear_response([("test", disabled), ("test1", disabled)])
    )
    api.add_response(f"/api/gears/test/{func}", method="POST", status=200)
    api.add_response(f"/api/gears/test1/{func}", method="POST", status=400)
    res = cli_admin.run(f"gear {func} test-gear", input=to_handle)
    assert res.exit_code == exp


@pytest.mark.parametrize("to_handle", ["a,b", "0,1"])
def test_gear_enable_disable_parse_error(cli_admin, api, to_handle, gear_response):
    api.add_response("/api/gears", gear_response([("test", True)]))
    api.add_response("/api/gears/test/enable", method="POST", status=200)
    res = cli_admin.run("gear enable test-gear", input=to_handle)
    assert res.exit_code == 1
    assert "Could not parse" in res.stderr
