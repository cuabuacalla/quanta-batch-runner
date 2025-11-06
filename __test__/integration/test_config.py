"""
Integration tests for various interactions with Domino to resolve config values

Must be run from within a Domino workspace due to using the API

The Domino install environment and project are annotated for each test as values are platform and/or project-specific
"""

import pytest

from quanta import config
from quanta.domino_ import Domino
from quanta.types_ import EnvironmentConfig, RuntimeConfig


@pytest.mark.parametrize(
    ["owner", "project", "job_id", "expected"],
    [
        pytest.param(
            "hutchpa2",
            "flows",
            "68da9ceeb9f78a3e35f766a7",
            RuntimeConfig(
                environment=EnvironmentConfig(
                    id="6862e3ab18cd5d5cbd36a1fd", revision="6862e3ab18cd5d5cbd36a1ff"
                ),
                hardware_tier="small-k8s",
            ),
            id="SBX",
            marks=[pytest.mark.domino(env="sbx", project="68a6136d98d9397b07058cf8")],
        )
    ],
)
def test_resolve_runtime(
    owner: str, project: str, job_id: str, expected: RuntimeConfig
):
    domino = Domino(owner, project)
    actual = config.resolve_runtime(domino, job_id)
    assert actual == expected
