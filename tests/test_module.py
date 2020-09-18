"""Test module docstring."""
import pytest

from package.module import square

# pylint: disable=missing-function-docstring


@pytest.mark.parametrize(
    "num, result",
    [
        [-1, 1],
        [0, 0],
        [1, 1],
        [2, 4],
    ],
)
def test_square(num, result):
    assert square(num) == result


def test_square_raises_on_none():
    with pytest.raises(TypeError):
        square(None)
