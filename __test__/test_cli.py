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
    ["args", "expected"],
    [
        pytest.param(
            Args(
                log_level="INFO",
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
            ),
            "stage:full",
            id="Full staging run",
        ),
        pytest.param(
            Args(
                log_level="INFO",
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.PROD,
            ),
            "prod:full",
            id="Full prod run",
        ),
        pytest.param(
            Args(
                log_level="INFO",
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
                subset=["ADAM.ADLB", "ADAM.ADAE"],
            ),
            "stage:[ADAM.ADAE_ADAM.ADLB]",
            id="Subset staging run",
        ),
        # Doesn't make sense to have a subset prod run
    ],
)
def test_name(args: Args, expected: str):
    actual = name(args)
    assert actual == expected


@pytest.mark.parametrize(
    ["subset", "expected"],
    [
        pytest.param([], [], id="Empty"),
        pytest.param(["ADAM.ADAE"], ["ADAM.ADAE"], id="Single"),
        pytest.param(
            ["ADAM.ADAE", "ADAM.ADSL"], ["ADAM.ADAE", "ADAM.ADSL"], id="Multiple list"
        ),
        pytest.param(
            ["ADAM.ADAE,ADAM.ADSL"], ["ADAM.ADAE", "ADAM.ADSL"], id="Mutliple CSV"
        ),
    ],
)
def test_parse_subset(subset: Collection[str], expected: Collection[str]):
    actual = parse_subset(subset)
    assert actual == expected
