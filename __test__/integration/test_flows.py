"""
Integration tests for various interactions with the Domino Flyte plugins

Must be run from within a Domino workspace due to how the plugins are implemented

The Domino install environment and project are annotated for each test as values are platform and/or project-specific
"""

from collections.abc import Mapping
from typing import Any

import pytest
from flytekitplugins.domino.task import (
    DatasetSnapshot,
    DominoJobConfig,
    EnvironmentRevisionSpecification,
    EnvironmentRevisionType,
    GitRef,
)

from quanta import flows
from quanta.types_ import DominoDataset, EnvironmentConfig, ResolvedSnapshotConfig


@pytest.mark.domino(env="sbx", project="68a6136d98d9397b07058cf8")
@pytest.mark.parametrize(
    ["kwargs", "expected"],
    [
        pytest.param(
            {
                "command": "/my/custom/program.sh",
                "artifacts_commit": "123456",
                "environment": EnvironmentConfig(id="123456", revision="123456"),
            },
            DominoJobConfig(
                "/my/custom/program.sh",
                CommitId="123456",
                EnvironmentId="123456",
                EnvironmentRevisionSpec=EnvironmentRevisionSpecification(
                    EnvironmentRevisionType.SomeRevision,
                    "123456",
                ),
                HardwareTierId="small-k8s",
                MainRepoGitRef=GitRef("head"),
                VolumeSizeGiB=10,
                ExternalVolumeMountIds=[],
                DatasetSnapshots=[],
            ),
            id="Custom environment",
        ),
        pytest.param(
            {
                "command": "/my/custom/program.sh",
                "artifacts_commit": "123456",
                "main_repo_git_ref": GitRef("branches", "test"),
            },
            DominoJobConfig(
                "/my/custom/program.sh",
                CommitId="123456",
                MainRepoGitRef=GitRef("branches", "test"),
                EnvironmentId="6862e3ab18cd5d5cbd36a1fd",
                EnvironmentRevisionSpec=EnvironmentRevisionSpecification(
                    EnvironmentRevisionType.SomeRevision,
                    "6862e3ab18cd5d5cbd36a1ff",
                ),
                HardwareTierId="small-k8s",
                VolumeSizeGiB=10,
                ExternalVolumeMountIds=[],
                DatasetSnapshots=[],
            ),
            id="Custom git ref",
        ),
        pytest.param(
            {
                "command": "/my/custom/program.sh",
                "artifacts_commit": "123456",
                "snapshots": [
                    ResolvedSnapshotConfig(
                        dataset=DominoDataset(name="test", id="123456"), version=1
                    )
                ],
            },
            DominoJobConfig(
                "/my/custom/program.sh",
                CommitId="123456",
                DatasetSnapshots=[DatasetSnapshot(Id="123456", Name="test", Version=1)],
                MainRepoGitRef=GitRef("head"),
                EnvironmentId="6862e3ab18cd5d5cbd36a1fd",
                EnvironmentRevisionSpec=EnvironmentRevisionSpecification(
                    EnvironmentRevisionType.SomeRevision,
                    "6862e3ab18cd5d5cbd36a1ff",
                ),
                HardwareTierId="small-k8s",
                VolumeSizeGiB=10,
                ExternalVolumeMountIds=[],
            ),
            id="Custom snapshots",
        ),
        # Technically already covered in other scenarios since default is empty list,
        # but also calling out explicitly here as its own scenario
        pytest.param(
            {"command": "/my/custom/program.sh", "artifacts_commit": "123456"},
            DominoJobConfig(
                "/my/custom/program.sh",
                CommitId="123456",
                DatasetSnapshots=[],
                MainRepoGitRef=GitRef("head"),
                EnvironmentId="6862e3ab18cd5d5cbd36a1fd",
                EnvironmentRevisionSpec=EnvironmentRevisionSpecification(
                    EnvironmentRevisionType.SomeRevision,
                    "6862e3ab18cd5d5cbd36a1ff",
                ),
                HardwareTierId="small-k8s",
                VolumeSizeGiB=10,
                ExternalVolumeMountIds=[],
            ),
            id="No snapshots",
        ),
    ],
)
def test_job_config_values(kwargs: Mapping[str, Any], expected: DominoJobConfig):
    actual = flows.job_config(**kwargs)
    assert actual == expected
