from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from typing_extensions import Self, override


class ConfigError(Exception):
    pass


class ProgramLevel(str, Enum):
    STAGE = ("stage", "stage")
    PROD = ("prod", "release")

    def __new__(cls, value: str, branch: str) -> Self:
        obj = super().__new__(cls, [value])
        obj._value_ = value
        obj.branch = branch  # pyright: ignore[reportAttributeAccessIssue]
        return obj

    @override
    def __str__(self) -> str:
        return self.value

    @override
    @classmethod
    def _missing_(cls, value: object) -> "ProgramLevel":
        """Enables case-insensitive enum construction"""
        return cls[str(value).upper()]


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
    program: Path
    "The program used to generate the deliverable (i.e. `ADSL.sas`)"
    depends: Collection[str] = field(default_factory=tuple[str])
    "List of other program-generated deliverables that this deliverable requires"
    snapshots: Collection[str] = field(default_factory=tuple[str])
    """
    The name of snapshots that this deliverable reads dependency files from (not program-generated).
    Must correspond to an entry defined in the `snapshots` section of the config file.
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
class ResolvedDeliverable:
    """Similar to `Deliverable` except all values have been resolved against Domino and other Deliverables within the config"""

    __program_path = "main/pgm"
    "The relative path where programs to be run are found within the main git repository"

    name: str
    group: str
    filename: Path
    command: str
    """
    Command line for executing the program.
    This includes the 'executor' used to run the program (i.e. `python`/`runR`/`runSAS`),
    as well as the path to the program relative to the main repo root.
    """
    environment: EnvironmentConfig
    snapshots: Collection[ResolvedSnapshotConfig] = field(
        default_factory=tuple[ResolvedSnapshotConfig]
    )
    depends: Collection["ResolvedDeliverable"] = field(
        default_factory=tuple["ResolvedDeliverable"]
    )

    @classmethod
    def from_config(
        cls,
        deliverable: Deliverable,
        snapshots: Mapping[str, ResolvedSnapshotConfig],
        registry: Mapping[str, "ResolvedDeliverable"],
        programs: Mapping[str, ProgramConfig],
    ) -> "ResolvedDeliverable":
        program_type = deliverable.program.suffix
        program_config = programs[program_type]

        return cls(
            name=deliverable.name,
            group=deliverable.group,
            filename=deliverable.filename,
            command=f"{program_config.executor} {cls.__program_path}/{deliverable.program}",
            depends=tuple(registry[item] for item in deliverable.depends),
            environment=program_config.environment,
            snapshots=tuple(snapshots[name] for name in deliverable.snapshots),
        )


@dataclass(frozen=True, kw_only=True)
class ResolvedBatchConfig:
    """Similar to `BatchConfig` except all values have been resolved against Domino (such as dataset/snapshot names)"""

    deliverables: Sequence[ResolvedDeliverable]
    output_dataset: DominoDataset
    artifacts_commit: str
    runtime_config: RuntimeConfig
