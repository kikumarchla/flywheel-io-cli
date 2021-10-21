def test_gear_list(cli, api, gear_response):
    api.add_response("/api/gears", gear_response([("test", False), ("test1", True)]))
    res = cli.run("gear list --filter gear.name=test -a -d -l 1000")
    assert res.exit_code == 0
    api_resp = api.pop_first()
    assert set(api_resp["params"]) == set(
        {
            "filter": "gear.name=test",
            "all_versions": True,
            "include_invalid": True,
            "limit": 1000,
        }
    )
