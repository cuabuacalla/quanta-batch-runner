import json
import logging
import os
from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from quanta.util import rethrow

from .domino_ import DatasetRwDetailsV1, Domino, ListEnvironmentsResponse

log = logging.getLogger(__name__)


class ConfigError(Exception):
    pass


class MissingEnvironmentError(ConfigError):
    pass


class DependencyNotFoundError(ConfigError):
    pass


@dataclass(frozen=True, kw_only=True)
class SnapshotConfig:
    # Name of the Domino dataset the snapshot is from
    dataset: str
    # The snapshot tag to use. This gets converted into the numeric snapshot version internally
    tag: str


@dataclass(frozen=True, kw_only=True)
class DominoDataset:
    name: str
    id: str


@dataclass(frozen=True, kw_only=True)
class ResolvedSnapshotConfig:
    """The same thing as `flytekitplugins.domino.task.DatasetSnapshot` but redefined here to avoid the import overhead"""

    dataset: DominoDataset
    snapshot_version: int


@dataclass(frozen=True, kw_only=True)
class Deliverable:
    """A batch run deliverable. Could be SDTM, ADaM, TFL, etc"""

    # The file name of the deliverable (ex: ADSL.sas7bdat)
    filename: Path
    # The program used to generate the deliverable (ex: ADSL.sas). Not used for inputs
    program: str | None = None
    # List of other deliverables that this deliverable requires. Not used for inputs
    depends: Collection[str] = field(default_factory=list[str])
    # The name of the snapshot defined in the `snapshots` section of the config file that this deliverable originates from.
    # Only used for inputs
    snapshot: str | None = None


DeliverableGroup = Mapping[str, Deliverable]


@dataclass(frozen=True, kw_only=True)
class BatchConfig:
    # Mapping of file extensions to the appropriate Domino compute environments to use for those programs
    environments: Mapping[str, str]
    # Mapping of names to snapshots to use for input data
    snapshots: Mapping[str, SnapshotConfig]
    # The name of the Domino dataset to export the outputs of the batch run to
    output_dataset: str
    # Mapping of deliverable types (i.e. SDTM, ADaM) and names to their definitions
    deliverables: Mapping[str, DeliverableGroup]

    def env(self, program: str) -> str:
        """Looks up the appropriate Domino environment for the given file extension/type"""
        return self.environments[Path(program).suffix.removeprefix(".")]

    def resolve(self, depend: str) -> Deliverable:
        """Looks up a deliverable dependency (ex: `SDTM.DM`) and returns the corresponding deliverable"""
        group, name = depend.split(".")
        return self.deliverables[group][name]

    def validate(self):
        """
        Validates the batch run config by checking the following:
            - All programs listed in deliverables have a corresponding environment
            - All dependencies listed for deliverables are defined in the config
        """
        log.info("Validating batch run config")
        deliverables = [
            item for group in self.deliverables.values() for item in group.values()
        ]

        log.debug("Validating environments")
        for item in deliverables:
            if item.program is not None:
                with rethrow(
                    KeyError,
                    as_=MissingEnvironmentError,
                    message=f"No environment configured for {Path(item.program).suffix}",
                ):
                    self.env(item.program)

        log.debug("Checking all dependencies are resolvable")
        for item in deliverables:
            if item.depends:
                for dependency in item.depends:
                    with rethrow(
                        KeyError,
                        as_=DependencyNotFoundError,
                        message=f"Could not resolve dependency {dependency}",
                    ):
                        self.resolve(dependency)

        log.info("Batch run config is valid")


@dataclass(frozen=True, kw_only=True)
class ResolvedBatchConfig(BatchConfig):
    """Similar to `BatchConfig` except all values have been resolved against Domino (such as dataset/snapshot names)"""

def version(file: Path) -> str:
    """
    Generates a consistent version identifier for a given config file.

    To avoid hashing nested Python objects, the contents of the config file are hashed instead.
    To avoid the hash changing due to whitespace differences, the loaded contents are re-serialized back into a string.
    Also, to avoid the hash changing if someone re-orders the JSON keys, the serialized output is sorted.
    """

    with open(file) as fp:
        data = json.load(fp)
    data_str = json.dumps(data, sort_keys=True)
    return hashlib.md5(data_str.encode()).hexdigest()


def load(config_path: Path) -> BatchConfig:
    log.info("Loading batch config from %s", config_path)
    with open(config_path, "r", encoding="utf8") as fp:
        data = json.load(fp)

    required_keys = BatchConfig.__dataclass_fields__.keys()
    missing = required_keys - data.keys()

    if missing:
        raise ConfigError(f"Missing required configration keys: {missing}")

    snapshots = {
        name: SnapshotConfig(**spec) for name, spec in data["snapshots"].items()
    }

    groups = defaultdict(dict)
    for group_name, group in data["deliverables"].items():
        for deliverable_name, spec in group.items():
            spec["filename"] = Path(
                spec["filename"]
            )  # Ugly hack since stdlib dataclass doesn't have field converters
            groups[group_name][deliverable_name] = Deliverable(
                name=deliverable_name, **spec
            )

    return BatchConfig(
        environments=data["environments"],
        snapshots=snapshots,
        output_dataset=data["output_dataset"],
        deliverables=groups,
    )


def resolve(domino: Domino, config: BatchConfig) -> ResolvedBatchConfig:
    """Resolves all config values against Domino and itself"""
    config.validate()
    log.info("Resolving config values against Domino")
    resolve_environments(domino.environments_list(), config.environments)
    snapshots = {
        name: resolve_snapshot(domino, spec) for name, spec in config.snapshots.items()
    }
    found_output_dataset = resolve_dataset(domino, config.output_dataset)
    output_dataset = DominoDataset(
        name=found_output_dataset["name"], id=found_output_dataset["id"]
    )
    return ResolvedBatchConfig(
        environments=config.environments,
        snapshots=snapshots,
        output_dataset=output_dataset,
        deliverables=config.deliverables,
    )


def resolve_environments(
    envs: Collection[ListEnvironmentsResponse], environments: Mapping[str, str]
):
    env_ids = {env["id"] for env in envs}
    for ext, env_id in environments.items():
        if env_id not in env_ids:
            raise MissingEnvironmentError(
                f"Environment {env_id} for type {ext} not found"
            )


def resolve_dataset(domino: Domino, dataset_name: str) -> DatasetRwDetailsV1:
    """Looks up a dataset by name in the current project. Supports project and imported datasets"""
    log.debug(
        "Resolving dataset name %s against project %s", dataset_name, domino.project_id
    )
    project_datasets = domino.list_datasets_v2(domino.project_id)
    shared_datasets_ids = domino.list_shared_datasets(domino.project_id)
    shared_datasets = [
        domino.get_dataset(dataset_id) for dataset_id in shared_datasets_ids
    ]
    dataset_names_map = {
        dataset["name"]: dataset for dataset in project_datasets + shared_datasets
    }
    log.debug("Found datasets for project %s: %s", domino.project_id, dataset_names_map)
    with rethrow(
        KeyError,
        as_=ConfigError,
        message=f"Unable to find dataset {dataset_name} in project or imported datasets",
    ):
        return dataset_names_map[dataset_name]


def resolve_snapshot(
    domino: Domino, snapshot: SnapshotConfig
) -> ResolvedSnapshotConfig:
    """Resolves a dataset name and snapshot tag into a spec for Flows"""
    log.debug("Resolving snapshot %s against project %s", snapshot, domino.project_id)
    dataset = resolve_dataset(domino, snapshot.dataset)
    with rethrow(
        KeyError,
        as_=ConfigError,
        message=f"Unable to find tag {snapshot.tag} in dataset {snapshot.dataset}",
    ):
        log.debug("Found tags for dataset snapshots: %s", dataset["tags"])
        snapshot_details = domino.get_snapshot(dataset["tags"][snapshot.tag])

    return ResolvedSnapshotConfig(
        dataset=DominoDataset(name=snapshot.dataset, id=dataset["id"]),
        snapshot_version=snapshot_details["version"],
    )
