import hashlib
import json
import logging
from collections.abc import Collection, Iterable, Mapping
from pathlib import Path

from .domino_ import DatasetRwDetailsV1, Domino, ListEnvironmentsResponse
from .types_ import (
    BatchConfig,
    ConfigError,
    Deliverable,
    DependencyNotFoundError,
    DominoDataset,
    InputDeliverable,
    MissingEnvironmentError,
    OutputDeliverable,
    ResolvedBatchConfig,
    ResolvedDeliverables,
    ResolvedSnapshotConfig,
    SnapshotConfig,
)
from .util import item_key, rethrow

log = logging.getLogger(__name__)


EXECUTORS = {".py": "python", ".R": "Rscript", ".sas": "sas"}
"Mapping of file types to the interpreter/executor for running them"

PROGRAM_PATH = "main/pgm"
"The relative path where programs to be run are found within the main git repository"


def validate(config: BatchConfig):
    """
    Validates the batch run config by checking the following:
        - All programs listed in deliverables have a corresponding environment
        - All dependencies listed for deliverables are defined in the config
    """
    log.info("Validating batch run config")
    deliverable_map = {item_key(item): item for item in config.deliverables}

    log.debug("Validating environments")
    for item in config.deliverables:
        if item.program:
            program_type = Path(item.program).suffix
            if program_type not in config.environments:
                raise MissingEnvironmentError(
                    f"No environment configured for {program_type}",
                )
            if program_type not in EXECUTORS:
                raise ConfigError(f"Unsupported program type: {program_type}")

    log.debug("Checking all dependencies are resolvable")
    for item in config.deliverables:
        if item.depends:
            for dependency in item.depends:
                if dependency not in deliverable_map:
                    raise DependencyNotFoundError(
                        f"Could not resolve dependency {dependency}"
                    )

    log.info("Batch run config is valid")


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
    log.debug("Calculated config version: %s", result)
    return result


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

    items = []
    for group_name, group in data["deliverables"].items():
        for deliverable_name, spec in group.items():
            filename = Path(spec["filename"])
            program = Path(spec["program"]) if "program" in spec else None
            items.append(
                Deliverable(
                    group=group_name,
                    name=deliverable_name,
                    filename=filename,
                    program=program,
                    depends=tuple(spec.get("depends", ())),
                    snapshot=spec.get("snapshot"),
                )
            )

    return BatchConfig(
        environments=data["environments"],
        snapshots=snapshots,
        output_dataset=data["output_dataset"],
        deliverables=items,
    )


def resolve_dependencies(
    deliverables: Iterable[Deliverable],
    environments: Mapping[str, str],
    snapshots: Mapping[str, ResolvedSnapshotConfig],
    subset: Collection[str] = (),
) -> ResolvedDeliverables:
    # Generalize subsets so the default is the set of everything
    expand_map = {item_key(item): item for item in deliverables}
    expand_items = {expand_map[name] for name in subset} or set(deliverables)
    expanded = expand(expand_items, expand_map)
    # Result will be in topological sort order
    expanded_ordered = sorted(expanded)

    # Create resolved inputs first since they have no dependencies
    inputs = [
        InputDeliverable.from_config(item, snapshots)
        for item in expanded_ordered
        if item.snapshot
    ]
    # Generate the initial registry from the resolved inputs
    registry = {item_key(item): item for item in inputs}
    # Go through and resolve each output one by one, updating the registry as we go
    outputs = []
    for item in expanded_ordered:
        if item.program:
            output = OutputDeliverable.from_config(item, registry, environments)
            outputs.append(output)
            registry[item_key(output)] = output  # pyright: ignore[reportArgumentType]

    return ResolvedDeliverables(inputs, outputs)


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

    inputs, outputs = resolve_dependencies(
        config.deliverables,
        config.environments,
        snapshots,
    )

    return ResolvedBatchConfig(
        output_dataset=output_dataset,
        inputs=inputs,
        outputs=outputs,
    )


def resolve_environments(
    envs: ListEnvironmentsResponse, environments: Mapping[str, str]
):
    env_ids = {env["id"] for env in envs["data"]}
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
    shared_datasets_ids = domino.list_shared_datasets(
        domino.project_id  # pyright: ignore [reportArgumentType]
    )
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
        version=snapshot_details["version"],
    )


def expand(
    items: set[Deliverable], registry: Mapping[str, Deliverable]
) -> set[Deliverable]:
    """
    Recursively expands a set of deliverables to all dependencies, including transients
    """
    depends = {registry[depend] for item in items for depend in item.depends}
    # Base case is empty dependency list, return the items as-is
    if not depends:
        return items
    # Otherwise recurse again to expand the dependencies
    new_deps = depends - items
    return items | expand(new_deps, registry)
