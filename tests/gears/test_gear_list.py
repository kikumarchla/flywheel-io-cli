import pytest

from .conftest import gear_response


@pytest.mark.parametrize(
    "arg_or_param,filter_",
    [
        ("--filter gear.name=test", "gear.name=test"),
        ("test", "gear.name=~test"),
        ("--filter gear.name=test test", "gear.name=test"),
    ],
)
def test_gear_list(cli, api, arg_or_param, filter_):
    api.add_response("/api/gears", gear_response([("test", False), ("test1", True)]))
    res = cli.run(f"gear list {arg_or_param} -a -d -l 1000")
    assert res.exit_code == 0
    api_resp = api.pop_first()
    assert set(api_resp["params"]) == set(
        {
            "filter": filter_,
            "all_versions": True,
            "include_invalid": True,
            "limit": 1000,
        }
    )
