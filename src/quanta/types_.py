from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import NamedTuple, TypeAlias

from typing_extensions import override


class ConfigError(Exception):
    pass


class MissingEnvironmentError(ConfigError):
    pass


class DependencyNotFoundError(ConfigError):
    pass


class ProgramLevel(Enum):
    STAGE = "stage"
    PROD = "prod"

    @override
    def __str__(self) -> str:
        return self.value

    @override
    @classmethod
    def _missing_(cls, value: object) -> "ProgramLevel":
        """Enables case-insensitive enum construction"""
        return cls(str(value).lower())


@dataclass(frozen=True, kw_only=True)
class EnvironmentConfig:
    id: str
    revision: str


@dataclass(frozen=True, kw_only=True)
class RuntimeConfig:
    environment: EnvironmentConfig
    hardware_tier: str


@dataclass(frozen=True, kw_only=True)
class ProgramConfig:
    environment: EnvironmentConfig
    executor: str


@dataclass(frozen=True, kw_only=True)
class SnapshotConfig:
    dataset: str
    "The name of the Domino dataset the snapshot is from"
    tag: str
    "The snapshot tag to use. This gets converted into the numeric snapshot version internally"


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


@dataclass(frozen=True, kw_only=True)
class BatchConfig:
    environments: Mapping[str, str]
    "Mapping of file extensions to the corresponding Domino environment to use for programs of that type"
    snapshots: Mapping[str, SnapshotConfig]
    "Mapping of names to snapshots to use for input data"
    output_dataset: str
    "The name of the Domino dataset to export the outputs of the batch run to"
    deliverables: Mapping[str, Deliverable]
    "Mapping of deliverable keys to definitions (i.e. SDTM.DM, ADAM.ADSL)"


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
            raise ValueError("Input deliverable must have a source snapshot defined")
        if deliverable.program:
            raise ValueError("Input deliverable cannot have a program defined")
        if deliverable.depends:
            raise ValueError("Input deliverable cannot have dependencies")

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

    __program_path = "main/pgm"
    "The relative path where programs to be run are found within the main git repository"

    name: str
    group: str
    filename: Path
    command: str
    """
    Command line for executing the program.
    This includes the 'executor' used to run the program (i.e. `python`/`Rscript`/`sas`),
    as well as the path to the program relative to the main repo root.
    """
    environment: EnvironmentConfig
    depends: Collection[ResolvedDeliverable]

    @classmethod
    def from_config(
        cls,
        deliverable: Deliverable,
        registry: Mapping[str, ResolvedDeliverable],
        program_configs: Mapping[str, ProgramConfig],
    ) -> "OutputDeliverable":
        if not deliverable.program:
            raise ValueError("Output deliverable must have a program defined")
        if not deliverable.depends:
            raise ValueError("Output deliverable must have dependencies defined")
        if deliverable.snapshot:
            raise ValueError("Output deliverable cannot have a snapshot defined")

        program_type = deliverable.program.suffix
        program_config = program_configs[program_type]

        return cls(
            name=deliverable.name,
            group=deliverable.group,
            filename=deliverable.filename,
            command=f"{program_config.executor} {cls.__program_path}/{deliverable.program}",
            depends=[registry[item] for item in deliverable.depends],
            environment=program_config.environment,
        )


@dataclass(frozen=True, kw_only=True)
class ResolvedBatchConfig:
    """Similar to `BatchConfig` except all values have been resolved against Domino (such as dataset/snapshot names)"""

    inputs: Collection[InputDeliverable]
    outputs: Collection[OutputDeliverable]
    output_dataset: DominoDataset
    artifacts_commit: str
    runtime_config: RuntimeConfig


class ResolvedDeliverables(NamedTuple):
    inputs: Collection[InputDeliverable]
    outputs: Sequence[OutputDeliverable]

    @override
    def __eq__(  # pyright: ignore [reportIncompatibleMethodOverride]
        self, value: "ResolvedDeliverables"
    ) -> bool:
        """Custom comparison function since 1 part of the tuple is unordered, and the other is ordered"""
        if not isinstance(value, self.__class__):
            return NotImplemented
        inputs_equal = set(self.inputs) == set(value.inputs)
        return inputs_equal and self.outputs == value.outputs
