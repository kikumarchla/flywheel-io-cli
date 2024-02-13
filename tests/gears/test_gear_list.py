import pytest

from .conftest import gear_response


@pytest.mark.parametrize(
    "cmd, args, expected_filter",
    [
        ("list", "test", "gear.name=~test"),
        ("ls", "--filter=gear.name=test", "gear.name=test"),
        ("ls", "--filter=gear.name=test test", "gear.name=test"),
    ],
)
def test_gear_list(cli, api, cmd, args, expected_filter):
    api.add_response("/api/gears", gear_response([("test", False), ("test1", True)]))
    res = cli.run(f"gear {cmd} {args} -a -d -l 1000")
    assert res.exit_code == 0
    api_request = api.pop_first()
    assert api_request["params"] == {
        "filter": expected_filter,
        "all_versions": "True",
        "include_invalid": "True",
        "limit": "1000",
    }
