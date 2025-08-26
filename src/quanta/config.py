import hashlib
import json
import logging
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import NamedTuple, TypeAlias

from typing_extensions import override

from .domino_ import DatasetRwDetailsV1, Domino, ListEnvironmentsResponse
from .util import item_key, rethrow

log = logging.getLogger(__name__)


class ConfigError(Exception):
    pass


class MissingEnvironmentError(ConfigError):
    pass


class DependencyNotFoundError(ConfigError):
    pass


EXECUTORS = {".py": "python", ".R": "Rscript", ".sas": "sas"}
"Mapping of file types to the interpreter/executor for running them"

PROGRAM_PATH = "main/pgm"
"The relative path where programs to be run are found within the main git repository"


class ProgramLevel(Enum):
    STAGE = "stage"
    PROD = "prod"

    @override
    def __str__(self) -> str:
        return self.value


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
    """
    The same thing as `flytekitplugins.domino.task.DatasetSnapshot`,
    but redefined here to avoid the import overhead
    """

    dataset: DominoDataset
    version: int


@dataclass(frozen=True, kw_only=True)
class Deliverable:
    """A batch run deliverable. Could be SDTM, ADaM, TFL, etc"""

    name: str
    "The deliverable name (i.e. `adsl`)"
    group: str
    "The category of the deliverable (i.e. `SDTM`, `ADaM`, `TFL`, etc)"
    filename: Path
    "The file name of the deliverable (i.e. `adsl.sas7bdat`)"
    program: Path | None = None
    "The program used to generate the deliverable (i.e. `ADSL.sas`). Not used for inputs"
    depends: Collection[str] = field(default_factory=tuple[str])
    "List of other deliverables that this deliverable requires. Not used for inputs"
    snapshot: str | None = None
    """
    The name of the snapshot that this deliverable originates from.
    Must correspond to an entry defined in the `snapshots` section of the config file.
    Only used for inputs
    """

    def __lt__(self, other: "Deliverable"):
        """
        Allows comparing and ordering against other Deliverable instances based on dependencies

        Returns `True` if `self` is a dependency of `other` (or should otherwise come first)
        """
        if not isinstance(other, self.__class__):
            return NotImplemented

        # If both `self` and `other` have no dependencies, keep original order (i.e. self < other)
        if not self.depends and not other.depends:
            return False
        # Items without dependencies by definition come first
        if not self.depends:
            return True
        if not other.depends:
            return False

        key = item_key(self)
        return key in other.depends


@dataclass(frozen=True, kw_only=True)
class BatchConfig:
    environments: Mapping[str, str]
    "Mapping of file extensions to the corresponding Domino environment to use for programs of that type"
    snapshots: Mapping[str, SnapshotConfig]
    "Mapping of names to snapshots to use for input data"
    output_dataset: str
    "The name of the Domino dataset to export the outputs of the batch run to"
    deliverables: Collection[Deliverable]
    "Collection of deliverable definitions (i.e. SDTM, ADaM)"

    def validate(self):
        """
        Validates the batch run config by checking the following:
            - All programs listed in deliverables have a corresponding environment
            - All dependencies listed for deliverables are defined in the config
        """
        log.info("Validating batch run config")
        deliverable_map = {item_key(item): item for item in self.deliverables}

        log.debug("Validating environments")
        for item in self.deliverables:
            if item.program:
                program_type = Path(item.program).suffix
                if program_type not in self.environments:
                    raise MissingEnvironmentError(
                        f"No environment configured for {program_type}",
                    )
                if program_type not in EXECUTORS:
                    raise ConfigError(f"Unsupported program type: {program_type}")

        log.debug("Checking all dependencies are resolvable")
        for item in self.deliverables:
            if item.depends:
                for dependency in item.depends:
                    if dependency not in deliverable_map:
                        raise DependencyNotFoundError(
                            f"Could not resolve dependency {dependency}"
                        )

        log.info("Batch run config is valid")


@dataclass(frozen=True, kw_only=True)
class InputDeliverable:
    """
    A specific variant of `Deliverable` that is an input.
    Contains a snapshot but no program.
    """

    name: str
    group: str
    filename: Path
    snapshot: ResolvedSnapshotConfig

    @classmethod
    def from_config(
        cls, deliverable: Deliverable, snapshots: Mapping[str, ResolvedSnapshotConfig]
    ) -> "InputDeliverable":
        if not deliverable.snapshot:
            raise ValueError("Input deliverable must have source snapshot defined")
        return cls(
            name=deliverable.name,
            group=deliverable.group,
            filename=deliverable.filename,
            snapshot=snapshots[deliverable.snapshot],
        )


# Have to use `TypeAlias` explicitly here due to forward ref
ResolvedDeliverable: TypeAlias = "InputDeliverable | OutputDeliverable"


@dataclass(frozen=True, kw_only=True)
class OutputDeliverable:
    """
    A specific variant of `Deliverable` that is an output/generated.
    Contains a program and dependencies, but no snapshot.
    """

    name: str
    group: str
    filename: Path
    command: str
    """
    Command line for executing the program.
    This includes the 'executor' used to run the program (i.e. `python`/`Rscript`/`sas`),
    as well as the path to the program relative to the main repo root.
    """
    environment: str
    depends: Collection[ResolvedDeliverable]

    @classmethod
    def from_config(
        cls,
        deliverable: Deliverable,
        registry: Mapping[str, ResolvedDeliverable],
        envs: Mapping[str, str],
    ) -> "OutputDeliverable":
        if not deliverable.program:
            raise ValueError("Output deliverable must have a program defined")
        if not deliverable.depends:
            raise ValueError("Output deliverable must have dependencies defined")

        program_type = deliverable.program.suffix
        executor = EXECUTORS[program_type]

        return cls(
            name=deliverable.name,
            group=deliverable.group,
            filename=deliverable.filename,
            command=f"{executor} {PROGRAM_PATH}/{deliverable.program}",
            depends=[registry[item] for item in deliverable.depends],
            environment=envs[program_type],
        )


@dataclass(frozen=True, kw_only=True)
class ResolvedBatchConfig:
    """Similar to `BatchConfig` except all values have been resolved against Domino (such as dataset/snapshot names)"""

    inputs: Collection[InputDeliverable]
    outputs: Collection[OutputDeliverable]
    output_dataset: DominoDataset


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


class ResolvedDeliverables(NamedTuple):
    inputs: Collection[InputDeliverable]
    outputs: Sequence[OutputDeliverable]

    @override
    def __eq__(self, value: "ResolvedDeliverables", /) -> bool:
        """Custom comparison function since 1 part of the tuple is unordered, and the other is ordered"""
        if not isinstance(value, self.__class__):
            return NotImplemented
        inputs_equal = set(self.inputs) == set(value.inputs)
        return inputs_equal and self.outputs == value.outputs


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
