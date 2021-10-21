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
