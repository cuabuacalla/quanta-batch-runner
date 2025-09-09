from collections.abc import Collection, Mapping
from os import PathLike
from pathlib import Path
from typing import TypeVar

import pytest
from flytekit import FlyteFile

from quanta import util

csvfile = FlyteFile[TypeVar("csv")]
sasfile = FlyteFile[TypeVar("sas")]

KeyT = TypeVar("KeyT")
ValueT = TypeVar("ValueT")


@pytest.mark.parametrize(
    ["path", "expected"],
    [
        pytest.param(Path("test.csv"), csvfile, id="Relative path"),
        pytest.param(Path("/mnt/data/test/test.csv"), csvfile, id="Absolute path"),
        pytest.param("main/pgm/test.sas", sasfile, id="Path string"),
    ],
)
def test_path_to_flytefile(path: PathLike, expected: FlyteFile):
    actual = util.filetype(path)
    assert (
        actual.extension() == expected.extension()
    )  # Normally would use `to_dict` but that's broken right now, see https://github.com/flyteorg/flyte/issues/6560


@pytest.mark.parametrize(
    ["input", "keys", "expected"],
    [
        pytest.param(
            {"a": 1, "b": 2, "c": 3},
            [],
            {"a": 1, "b": 2, "c": 3},
            id="Empty",
        ),
        pytest.param(
            {"a": 1, "b": 2, "c": 3},
            ["a"],
            {"a": 1},
            id="Single",
        ),
        pytest.param(
            {"a": 1, "b": 2, "c": 3},
            ["a", "c"],
            {"a": 1, "c": 3},
            id="Multiple",
        ),
    ],
)
def test_slice_dict(
    input: Mapping[KeyT, ValueT],
    keys: Collection[KeyT],
    expected: Mapping[KeyT, ValueT],
):
    actual = util.slice_dict(input, keys)
    assert actual == expected
