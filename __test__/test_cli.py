from collections.abc import Sequence
from pathlib import Path

import pytest

from quanta.__main__ import Args, arguments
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
