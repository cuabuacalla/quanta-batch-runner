import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from unittest.mock import create_autospec

import pytest

from __test__ import TEST_DATA
from quanta import config
from quanta.domino_ import Domino
from quanta.types_ import DominoDataset, ResolvedSnapshotConfig, SnapshotConfig

RESPONSES = TEST_DATA / "domino"

JsonDict = Mapping[str, Any]


def load_responses(path: Path) -> Mapping[str, JsonDict]:
    responses = {}
    for file in path.iterdir():
        if file.is_file():
            with open(file, encoding="utf8") as fp:
                responses[file.stem] = json.load(fp)
    return responses


@pytest.fixture
def domino() -> Domino:
    mock = create_autospec(Domino, project_id="67472f63444ce76642206525")
    mock.list_datasets_v2.side_effect = load_responses(
        RESPONSES / "list-datasets-v2"
    ).get
    mock.get_dataset.side_effect = load_responses(RESPONSES / "get-dataset").get
    mock.list_shared_datasets.side_effect = load_responses(
        RESPONSES / "list-shared-datasets"
    ).get
    mock.get_snapshot.side_effect = load_responses(RESPONSES / "get-snapshot").get

    yield mock


@pytest.mark.parametrize(
    ["name", "expected"],
    [
        pytest.param(
            "STAGED",
            DominoDataset(name="STAGED", id="67472fb4444ce76642206536"),
            id="Project dataset",
        ),
        # TODO: What to do if project & shared dataset with same name?
        pytest.param(
            "PROD",
            DominoDataset(name="PROD", id="67472c0d3a2d9d11298a5a38"),
            id="Shared dataset",
        ),
    ],
)
def test_resolve_dataset(name: str, expected: DominoDataset, domino: Domino):
    resolved = config.resolve_dataset(domino, name)
    assert DominoDataset(name=resolved["name"], id=resolved["id"]) == expected


@pytest.mark.parametrize(
    ["snapshot", "expected"],
    [
        pytest.param(
            SnapshotConfig(dataset="STAGED", tag="TEST"),
            ResolvedSnapshotConfig(
                dataset=DominoDataset(name="STAGED", id="67472fb4444ce76642206536"),
                version=1,
            ),
            id="Project dataset",
        ),
        pytest.param(
            SnapshotConfig(dataset="PROD", tag="SDTM_20250203"),
            ResolvedSnapshotConfig(
                dataset=DominoDataset(name="PROD", id="67472c0d3a2d9d11298a5a38"),
                version=5,
            ),
            id="Shared dataset",
        ),
    ],
)
def test_resolve_snapshot(
    snapshot: SnapshotConfig, expected: ResolvedSnapshotConfig, domino: Domino
):
    assert config.resolve_snapshot(domino, snapshot) == expected


@pytest.mark.parametrize(
    ["owner", "project", "expected"],
    [
        pytest.param(
            "hutchpa2",
            "quanta-batch-runner",
            "2391d86684f3b42b5d87cc488a54ba2ec9e8e264",
            id="SBX",
            marks=[pytest.mark.domino(env="sbx")],
        )
    ],
)
def test_get_initial_commit(owner: str, project: str, expected: str):
    domino = Domino(owner, project)
    actual = domino.get_initial_commit()
    assert actual == expected
