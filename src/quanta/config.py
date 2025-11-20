import hashlib
import json
import logging
import os
from collections import OrderedDict
from collections.abc import Collection, Mapping, MutableMapping, Sequence
from graphlib import TopologicalSorter
from pathlib import Path

from requests import HTTPError
from requests import codes as status

from .domino_ import DatasetRwDetailsV1, Domino
from .types_ import (
    BatchConfig,
    ConfigError,
    Deliverable,
    DominoDataset,
    EnvironmentConfig,
    ProgramConfig,
    ResolvedBatchConfig,
    ResolvedDeliverable,
    ResolvedSnapshotConfig,
    RuntimeConfig,
    SnapshotConfig,
)
from .util import item_key, rethrow

EXECUTORS = {".py": "python", ".R": "runR", ".sas": "runSAS"}
"Mapping of file types to the interpreter/executor for running them"

log = logging.getLogger(__name__)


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
    result = hashlib.md5(data_str.encode()).hexdigest()
    log.debug("Calculated config version: %r", result)
    return result


def validate(config: BatchConfig):
    """
    Validates the batch run config by checking the following:
        - All programs listed in deliverables have a corresponding environment
        - All dependencies listed for deliverables are defined in the config
        - All required config keys are present
    """
    log.info("Validating batch run config")

    log.debug("Checking config keys")
    for item in config.deliverables.values():
        if item.depends and not item.program:
            # Cannot have deliverable with dependencies but no program
            raise ConfigError(f"Missing program for deliverable: {item_key(item)}")

    log.debug("Validating environments")
    for item in config.deliverables.values():
        if item.program:
            program_type = Path(item.program).suffix
            if program_type not in config.environments:
                raise ConfigError(
                    f"No environment configured for {program_type}",
                )
            if program_type not in EXECUTORS:
                raise ConfigError(f"Unsupported program type: {program_type}")

    log.debug("Checking all dependencies are resolvable")
    for item in config.deliverables.values():
        if item.depends:
            for dependency in item.depends:
                if dependency not in config.deliverables:
                    raise ConfigError(f"Could not resolve dependency {dependency}")

    log.info("Batch run config is valid")


def load(config_path: Path) -> BatchConfig:
    """
    Loads a batch config from a file.

    This function merely reads the contents into the shape of a `BatchConfig` object,
    it does not perform any validation or resolution.
    """
    log.info("Loading batch config from %s", config_path)
    with open(config_path, "r", encoding="utf8") as fp:
        data = json.load(fp)

    required_keys = ["output_dataset", "deliverables", "environments", "snapshots"]
    missing = required_keys - data.keys()

    if missing:
        raise ConfigError(f"Missing required configration keys: {missing}")

    snapshots = {
        name: SnapshotConfig(**spec) for name, spec in data["snapshots"].items()
    }

    required_keys = ["filename", "program"]
    items = {}
    for group_name, group in data["deliverables"].items():
        for deliverable_name, spec in group.items():
            missing = required_keys - spec.keys()
            if missing:
                raise ConfigError(
                    f"Deliverable [{group_name}.{deliverable_name}] missing required configration keys: {missing}"
                )
            filename = Path(spec["filename"])
            program = Path(spec["program"])
            deliverable = Deliverable(
                group=group_name,
                name=deliverable_name,
                filename=filename,
                program=program,
                depends=tuple(spec.get("depends", ())),
                snapshots=tuple(spec.get("snapshots", ())),
            )
            key = item_key(deliverable)
            items[key] = deliverable

    return BatchConfig(
        environments=data["environments"],
        snapshots=snapshots,
        output_dataset=data["output_dataset"],
        deliverables=items,
    )


def resolve_dependencies(
    deliverables: Mapping[str, Deliverable],
    environments: Mapping[str, EnvironmentConfig],
    snapshots: Mapping[str, ResolvedSnapshotConfig],
    subset: Collection[str] = (),
) -> Sequence[ResolvedDeliverable]:
    program_configs = {
        suffix: ProgramConfig(environment=env, executor=EXECUTORS[suffix])
        for suffix, env in environments.items()
    }

    # Generalize subsets so the default is the set of everything
    node_list = expand(set(subset or deliverables.keys()), deliverables)
    graph = {
        key: value.depends for key, value in deliverables.items() if key in node_list
    }
    sorter = TopologicalSorter(graph)
    ordered = [deliverables[key] for key in sorter.static_order()]

    # Regular dicts preserve insertion order since 3.7, but being explicit here
    registry: MutableMapping[str, ResolvedDeliverable] = OrderedDict()
    # Go through and resolve each output one by one, updating the registry as we go
    for item in ordered:
        deliverable = ResolvedDeliverable.from_config(
            item, snapshots, registry, program_configs
        )
        registry[item_key(deliverable)] = deliverable

    return list(registry.values())


def resolve_runtime(domino: Domino, job_id: str) -> RuntimeConfig:
    log.debug("Resolving current runtime config")
    resp = domino.job_runtime_execution_details(job_id)
    env = EnvironmentConfig(
        id=resp["environment"]["environmentId"],
        revision=resp["environment"]["environmentRevisionId"],
    )
    return RuntimeConfig(environment=env, hardware_tier=resp["hardwareTier"]["id"])


def resolve(
    domino: Domino, config: BatchConfig, subset: Collection[str]
) -> ResolvedBatchConfig:
    """Resolves all config values against Domino and itself"""

    log.info("Resolving config values against Domino")
    log.debug("Resolving current execution environment")
    runtime = resolve_runtime(domino, job_id=os.environ["DOMINO_RUN_ID"])
    resolved_envs = resolve_environments(domino, config.environments)
    snapshots = {
        name: resolve_snapshot(domino, spec) for name, spec in config.snapshots.items()
    }
    found_output_dataset = resolve_dataset(domino, config.output_dataset)
    output_dataset = DominoDataset(
        name=found_output_dataset["name"], id=found_output_dataset["id"]
    )

    resolved = resolve_dependencies(
        config.deliverables,
        resolved_envs,
        snapshots,
        subset,
    )

    return ResolvedBatchConfig(
        output_dataset=output_dataset,
        deliverables=resolved,
        artifacts_commit=domino.get_initial_commit(),
        runtime_config=runtime,
    )


def resolve_environments(
    domino: Domino, envs: Mapping[str, str]
) -> Mapping[str, EnvironmentConfig]:
    results = {}
    for ext, env_id in envs.items():
        with rethrow(
            HTTPError,
            as_=ConfigError,
            message=f"Environment {env_id} for type {ext} not found. Pleasre ensure the environment ID is correct and exists in Domino",
        ):
            rev = domino.get_environment_revision(env_id)
            results[ext] = EnvironmentConfig(id=env_id, revision=rev)
    return results


def resolve_dataset(domino: Domino, dataset_name: str) -> DatasetRwDetailsV1:
    """Looks up a dataset by name in the current project. Supports project and imported datasets"""
    log.debug(
        "Resolving dataset name %r against project %r", dataset_name, domino.project_id
    )
    project_datasets = domino.list_datasets_v2(domino.project_id)
    log.debug("Project datasets for %r: %r", domino.project_id, project_datasets)
    shared_datasets_ids = domino.list_shared_datasets(
        domino.project_id  # pyright: ignore [reportArgumentType]
    )
    log.debug("Shared dataset ids for %r: %r", domino.project_id, shared_datasets_ids)
    shared_datasets: list[DatasetRwDetailsV1] = []
    for dataset_id in shared_datasets_ids:
        try:
            shared_datasets.append(domino.get_dataset(dataset_id))
        except HTTPError as err:
            match err.response.status_code:
                case status.forbidden:  # pylint: disable=no-member
                    log.warning(
                        "Unable to retrieve details for dataset %r, please ensure you have the correct permissions to access the dataset",
                        dataset_id,
                    )
                case _:
                    raise HTTPError from err
    log.debug("Shared datasets for %r: %r", domino.project_id, shared_datasets)
    dataset_names_map = {
        dataset["name"]: dataset for dataset in project_datasets + shared_datasets
    }
    log.debug("Found datasets for project %r: %r", domino.project_id, dataset_names_map)
    with rethrow(
        KeyError,
        as_=ConfigError,
        message=f"Unable to find dataset {dataset_name} in project or imported datasets. Please ensure the dataset exists and you have the correct permissions",
    ):
        return dataset_names_map[dataset_name]


def resolve_snapshot(
    domino: Domino, snapshot: SnapshotConfig
) -> ResolvedSnapshotConfig:
    """Resolves a dataset name and snapshot tag into a spec for Flows"""
    log.debug("Resolving snapshot %r against project %r", snapshot, domino.project_id)
    dataset = resolve_dataset(domino, snapshot.dataset)
    log.debug("Dataset for snapshot: %r", dataset)
    with rethrow(
        KeyError,
        as_=ConfigError,
        message=f"Unable to find tag {snapshot.tag} in dataset {snapshot.dataset}. Please ensure the snapshot exists and is tagged",
    ):
        log.debug("Found tags for dataset snapshots: %r", dataset["tags"])
        snapshot_details = domino.get_snapshot(dataset["tags"][snapshot.tag])
        log.debug("Snapshot details: %r", snapshot_details)

    return ResolvedSnapshotConfig(
        dataset=DominoDataset(name=snapshot.dataset, id=dataset["id"]),
        version=snapshot_details["version"],
    )


def expand(items: set[str], registry: Mapping[str, Deliverable]) -> set[str]:
    """
    Recursively expands a set of deliverables to all dependencies, including transients

    For example, specifying `{ADAM.ADAE}` will be expanded into:
        `{ADAM.ADAE, ADAM.ADSL, SDTM.AE, SDTM.DM}`
    """
    depends = {depend for item in items for depend in registry[item].depends}
    # Base case is empty dependency list, return the items as-is
    if not depends:
        return items
    # Otherwise recurse again to expand the dependencies
    new_deps = depends - items
    return items | expand(new_deps, registry)
