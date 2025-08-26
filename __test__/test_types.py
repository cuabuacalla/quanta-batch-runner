from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

import pytest

from quanta.types_ import (
    Deliverable,
    DominoDataset,
    InputDeliverable,
    ResolvedSnapshotConfig,
)
from quanta.util import ErrorT


@pytest.mark.parametrize(
    ["deliverable", "snapshots", "error"],
    [
        pytest.param(
            Deliverable(
                name="TEST",
                group="FAIL",
                filename=Path("fail.csv"),
            ),
            {},
            ValueError,
            id="Missing snapshot",
        ),
        pytest.param(
            Deliverable(
                name="TEST",
                group="FAIL",
                filename=Path("fail.csv"),
                snapshot="FOO",
                program=Path("fail.sas"),
            ),
            {
                "FOO": ResolvedSnapshotConfig(
                    dataset=DominoDataset(name="test", id="123456"), version=1
                )
            },
            ValueError,
            id="Includes program",
        ),
        pytest.param(
            Deliverable(
                name="TEST",
                group="FAIL",
                filename=Path("fail.csv"),
                snapshot="FOO",
                depends=["FAIL.BAR"],
            ),
            {
                "FOO": ResolvedSnapshotConfig(
                    dataset=DominoDataset(name="test", id="123456"), version=1
                )
            },
            ValueError,
            id="Includes dependencies",
        ),
    ],
)
def test_create_input_deliverable_fails(
    deliverable: Deliverable,
    snapshots: Mapping[str, ResolvedSnapshotConfig],
    error: type[ErrorT],
):
    with pytest.raises(error):
        InputDeliverable.from_config(deliverable, snapshots)
