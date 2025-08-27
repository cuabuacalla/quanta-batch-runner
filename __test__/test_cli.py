from collections.abc import Sequence
from pathlib import Path

import pytest

from quanta.__main__ import Args, arguments, name
from quanta.types_ import ProgramLevel


@pytest.mark.parametrize(
    ["arglist", "expected"],
    [
        pytest.param(
            [],
            Args(
                debug=False,
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
                deliverables=[],
            ),
            id="None",
        ),
        pytest.param(
            ["ADAM.ADAE"],
            Args(
                debug=False,
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
                deliverables=["ADAM.ADAE"],
            ),
            id="Single",
        ),
        pytest.param(
            ["ADAM.ADLB", "ADAM.ADLBHY"],
            Args(
                debug=False,
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
                deliverables=["ADAM.ADLB", "ADAM.ADLBHY"],
            ),
            id="Multiple",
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
                debug=False,
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
            ),
            "stage:full",
            id="Full staging run",
        ),
        pytest.param(
            Args(
                debug=False,
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.PROD,
            ),
            "prod:full",
            id="Full prod run",
        ),
        pytest.param(
            Args(
                debug=False,
                config=Path("/mnt/code/batch.json"),
                level=ProgramLevel.STAGE,
                deliverables=["ADAM.ADLB", "ADAM.ADAE"],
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
