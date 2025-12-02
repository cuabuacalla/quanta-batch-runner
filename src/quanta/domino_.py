import logging
import operator
from collections.abc import Collection, Mapping, MutableMapping, Sequence
from typing import Any, TypedDict

from domino import Domino as DominoBase

# The following classes are partially-typed JSON responses from the Domino API.
# Only relevant fields from the response body are included for brevity


class DominoResponse(TypedDict):
    id: str
    name: str


class DatasetRwDetailsV1(DominoResponse):
    snapshotIds: Collection[str]
    tags: Mapping[str, str]


class DatasetRwSnapshotDto(DominoResponse):
    datasetId: str
    version: int


class ArtifactRepoCommitDto(TypedDict):
    id: str
    name: str
    commitTime: int


commit_time = operator.itemgetter("commitTime")

log = logging.getLogger(__name__)


class Domino(DominoBase):
    """Extended Domino client to include missing endpoints"""

    def __init__(
        self,
        owner: str,
        project: str,
        api_key: str | None = None,
        host: str | None = None,
        domino_token_file: str | None = None,
        auth_token: str | None = None,
        api_proxy: str | None = None,
    ):
        super().__init__(
            f"{owner}/{project}",
            api_key,
            host,
            domino_token_file,
            auth_token,
            api_proxy,
        )
        self.host = self._routes.host

    def list_datasets_v2(
        self, project_id: str | None = None
    ) -> list[DatasetRwDetailsV1]:
        url = f"{self.host}/api/datasetrw/v2/datasets"
        params: MutableMapping[str, Any] = {"includeProjectInfo": False}
        if project_id:
            params["projectIdsToInclude"] = project_id
        log.debug(f"list_datasets_v2: {params}")
        response = self.request_manager.get(url, params=params).json()
        return [item["dataset"] for item in response["datasets"]]

    def get_snapshot(self, snapshot_id: str) -> DatasetRwSnapshotDto:
        # Have to use v4 endpoint as public one doesn't include snapshot version number for some reason
        url = f"{self.host}/v4/datasetrw/snapshot/{snapshot_id}"
        log.debug(f"get_snapshot: {snapshot_id}")
        return self._get(url)["snapshot"]

    def get_dataset(self, dataset_id: str) -> DatasetRwDetailsV1:
        url = f"{self.host}/api/datasetrw/v1/datasets/{dataset_id}"
        log.debug(f"get_dataset: {dataset_id}")
        return self._get(url)["dataset"]

    def list_shared_datasets(self, project_id: str) -> list[str]:
        url = f"{self.host}/api/projects/v1/projects/{project_id}/shared-datasets"
        log.debug(f"list_shared_datasets: {project_id}")
        return self._get(url)["dataset"]["sharedDatasetIds"]

    def get_environment_revision(self, env_id: str) -> str:
        """Retrieves the active revision for a compute environment"""
        url = f"{self.host}/api/environments/v1/environments/{env_id}"
        resp = self._get(url)
        return resp["environment"]["selectedRevision"]["id"]

    def get_initial_commit(self) -> str:
        """Retrieves the initial commit in the artifacts repo"""
        url = f"{self.host}/v4/projects/{self.project_id}/commits"
        results: Sequence[ArtifactRepoCommitDto] = self._get(url)
        return sorted(results, key=commit_time)[0]["id"]
