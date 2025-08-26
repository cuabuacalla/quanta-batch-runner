from collections.abc import Iterable, Sequence

import pytest

from quanta.types_ import Deliverable

from . import DELIVERABLES


@pytest.mark.parametrize(
    ["inputs", "expected"],
    [
        pytest.param(
            [DELIVERABLES["ADSL"], DELIVERABLES["DM"]],
            [DELIVERABLES["DM"], DELIVERABLES["ADSL"]],
            id="Simple",
        ),
        pytest.param(
            [DELIVERABLES["TEST1"], DELIVERABLES["TEST2"], DELIVERABLES["DM"]],
            [
                DELIVERABLES["DM"],
                DELIVERABLES["TEST1"],
                DELIVERABLES["TEST2"],
            ],
            id="Transient",
        ),
        pytest.param(
            {
                DELIVERABLES["ADSL"],
                DELIVERABLES["DM"],
                DELIVERABLES["ADLBHY"],
                DELIVERABLES["ADLB"],
                DELIVERABLES["LB"],
            },
            [
                DELIVERABLES["DM"],
                DELIVERABLES["LB"],
                DELIVERABLES["ADSL"],
                DELIVERABLES["ADLB"],
                DELIVERABLES["ADLBHY"],
            ],
            id="Complex",
        ),
    ],
)
def test_deliverable_ordering(
    inputs: Iterable[Deliverable], expected: Sequence[Deliverable]
):
    actual = sorted(inputs)
    assert actual == expected
