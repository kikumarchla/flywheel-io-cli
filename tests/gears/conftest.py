import pytest

from ..conftest import assets  # pylint: disable=unused-import


@pytest.fixture
def gear_response():
    def make_gears(gear_def):
        gears = []
        for id_, invalid in gear_def:
            gears.append(
                {
                    "_id": id_,
                    "gear": {
                        "label": "Test gear",
                        "name": "test-gear",
                        "version": "0.1.0",
                        "custom": {"flywheel": {"invalid": invalid}},
                    },
                }
            )
        return gears

    return make_gears


@pytest.fixture
def mock_push_response():
    def gen():
        example_out = [
            {"status": "The push refers to repository [test/test]"},
            {"status": "Preparing", "progressDetail": {}, "id": "df11e617ad52"},
            {"status": "Preparing", "progressDetail": {}, "id": "696dc38bf982"},
            {"status": "Preparing", "progressDetail": {}, "id": "00bcea93703b"},
            {"status": "Preparing", "progressDetail": {}, "id": "688e187d6c79"},
            {"status": "Waiting", "progressDetail": {}, "id": "00bcea93703b"},
            {"status": "Waiting", "progressDetail": {}, "id": "688e187d6c79"},
            {
                "status": "Pushing",
                "progressDetail": {"current": 1024, "total": 82601},
                "id": "696dc38bf982",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 100864, "total": 82601},
                "id": "696dc38bf982",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 496128, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 2462208, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 5411328, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 9842688, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 14248960, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 17680896, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 20641280, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 23577600, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 26502144, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 29438976, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 32390656, "total": 47366212},
                "id": "df11e617ad52",
            },
            {"status": "Pushed", "progressDetail": {}, "id": "696dc38bf982"},
            {
                "status": "Pushing",
                "progressDetail": {"current": 34848256, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 37799936, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 40751616, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 43670528, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 45652992, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Pushing",
                "progressDetail": {"current": 47407616, "total": 47366212},
                "id": "df11e617ad52",
            },
            {
                "status": "Layer already exists",
                "progressDetail": {},
                "id": "00bcea93703b",
            },
            {
                "status": "Layer already exists",
                "progressDetail": {},
                "id": "688e187d6c79",
            },
            {"status": "Pushed", "progressDetail": {}, "id": "df11e617ad52"},
            {
                "progressDetail": {},
                "aux": {
                    "Tag": "1.1.1-release-1",
                    "Digest": "sha256:1e7b3b2918d55b0a7b",
                    "Size": 3689,
                },
            },
        ]
        for line in example_out:
            yield line

    return gen


@pytest.fixture
def empty_push():
    def gen():
        yield {}

    return gen
