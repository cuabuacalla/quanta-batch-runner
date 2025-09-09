from collections.abc import Collection, Sequence
from pathlib import Path

import pytest

from quanta.__main__ import Args, arguments, name, parse_subset
from quanta.types_ import ProgramLevel


@pytest.mark.parametrize(
    ["arglist", "expected"],
    [
        pytest.param(
            [],
            Args(
                log_level="INFO",
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
            ),
            id="None",
        ),
        pytest.param(
            ["--subset", "ADAM.ADAE"],
            Args(
                log_level="INFO",
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
                subset=["ADAM.ADAE"],
            ),
            id="Single",
        ),
        pytest.param(
            ["--subset", "ADAM.ADLB", "ADAM.ADLBHY"],
            Args(
                log_level="INFO",
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
                subset=["ADAM.ADLB", "ADAM.ADLBHY"],
            ),
            id="Multiple",
        ),
        pytest.param(
            ["--subset", "ADAM.ADLB,ADAM.ADLBHY"],
            Args(
                log_level="INFO",
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
                subset=["ADAM.ADLB,ADAM.ADLBHY"],
            ),
            id="Multiple CSV",
        ),
    ],
)
def test_subset_arg(arglist: Sequence[str], expected: Args):
    actual = arguments(arglist)
    assert actual == expected


@pytest.mark.parametrize(
    ["level", "subset", "expected"],
    [
        pytest.param(
            ProgramLevel.STAGE,
            [],
            "stage:full",
            id="Full staging run",
        ),
        pytest.param(
            ProgramLevel.PROD,
            [],
            "prod:full",
            id="Full prod run",
        ),
        pytest.param(
            ProgramLevel.STAGE,
            ["ADAM.ADLB", "ADAM.ADAE"],
            "stage:[ADAM.ADAE_ADAM.ADLB]",
            id="Subset staging run",
        ),
        pytest.param(
            ProgramLevel.STAGE,
            ["ADAM.ADLB,ADAM.ADAE"],
            "stage:[ADAM.ADAE_ADAM.ADLB]",
            id="Subset CSV",
            marks=[
                pytest.mark.xfail(
                    reason="Subset arg needs to be normalized before passing to `name` function"
                )
            ],
        ),
        # Doesn't make sense to have a subset prod run
    ],
)
def test_name(level: ProgramLevel, subset: Collection[str], expected: str):
    actual = name(level, subset)
    assert actual == expected


@pytest.mark.parametrize(
    ["subset", "expected"],
    [
        pytest.param([], [], id="Empty"),
        pytest.param(["ADAM.ADAE"], ["ADAM.ADAE"], id="Single"),
        pytest.param(
            ["ADAM.ADAE", "ADAM.ADSL"],
            ["ADAM.ADAE", "ADAM.ADSL"],
            id="Multiple list",
        ),
        pytest.param(
            ["ADAM.ADAE,ADAM.ADSL"],
            ["ADAM.ADAE", "ADAM.ADSL"],
            id="Mutliple CSV",
        ),
        pytest.param([""], [], id="Empty list item (Launcher)"),
    ],
)
def test_parse_subset(subset: Collection[str], expected: Collection[str]):
    actual = parse_subset(subset)
    assert actual == expected
