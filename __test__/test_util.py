from os import PathLike
from pathlib import Path
from typing import TypeVar

import pytest
from flytekit import FlyteFile

from quanta import util

csvfile = FlyteFile[TypeVar("csv")]
sasfile = FlyteFile[TypeVar("sas")]
logfile = FlyteFile[TypeVar("log")]


@pytest.mark.parametrize(
    ["path", "expected"],
    [
        pytest.param(Path("test.csv"), csvfile, id="Relative path"),
        pytest.param(Path("/mnt/data/test/test.csv"), csvfile, id="Absolute path"),
        pytest.param("main/pgm/test.sas", sasfile, id="Path string"),
    ],
)
def test_path_to_flytefile(path: PathLike, expected: FlyteFile):
    actual = util.flyte_file(path)
    assert (
        actual.extension() == expected.extension()
    )  # Normally would use `to_dict` but that's broken right now, see https://github.com/flyteorg/flyte/issues/6560
