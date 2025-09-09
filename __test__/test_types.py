from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

import pytest

from quanta.types_ import (
    Deliverable,
    DominoDataset,
    InputDeliverable,
    OutputDeliverable,
    ProgramConfig,
    ResolvedDeliverable,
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


@pytest.mark.parametrize(
    ["deliverable", "registry", "program_configs", "error"],
    [
        pytest.param(
            Deliverable(
                name="TEST",
                group="FAIL",
                filename=Path("fail.csv"),
                depends=["FAIL.FOO"],
            ),
            {},
            {},
            ValueError,
            id="Missing program",
        ),
        pytest.param(
            Deliverable(
                name="TEST",
                group="FAIL",
                filename=Path("fail.csv"),
                program=Path("fail.sas"),
            ),
            {},
            {},
            ValueError,
            id="Missing dependencies",
        ),
        pytest.param(
            Deliverable(
                name="TEST",
                group="FAIL",
                filename=Path("fail.csv"),
                program=Path("fail.sas"),
                depends=["FAIL.FOO"],
                snapshot="BAR",
            ),
            {},
            {},
            ValueError,
            id="Includes snapshot",
        ),
    ],
)
def test_create_output_deliverable_fails(
    deliverable: Deliverable,
    registry: Mapping[str, ResolvedDeliverable],
    program_configs: Mapping[str, ProgramConfig],
    error: type[ErrorT],
):
    with pytest.raises(error):
        OutputDeliverable.from_config(deliverable, registry, program_configs)
