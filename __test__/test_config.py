from collections.abc import Collection, Mapping, Sequence
from pathlib import Path

import pytest

from quanta import config
from quanta.types_ import (
    BatchConfig,
    ConfigError,
    Deliverable,
    EnvironmentConfig,
    ResolvedDeliverable,
    ResolvedSnapshotConfig,
)

from . import (
    DELIVERABLES,
    ENVIRONMENTS,
    RESOLVED_DELIVERABLES,
    RESOLVED_SNAPSHOTS,
    SNAPSHOTS,
    TEST_DATA,
)

CONFIGS = TEST_DATA / "configs"


@pytest.mark.parametrize(
    ["file"],
    [
        pytest.param(CONFIGS / "invalid" / "empty.json", id="Empty config"),
        pytest.param(
            CONFIGS / "invalid" / "missing_output_dataset.json",
            id="Missing output dataset",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_envs.json",
            id="Missing environments",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_snapshots.json",
            id="Missing snapshots",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_deliverables.json",
            id="Missing deliverables",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_env.json",
            id="Missing environment mapping for file type",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_deps.json",
            id="Missing dependency definition",
        ),
        pytest.param(
            CONFIGS / "invalid" / "unknown_executor.json",
            id="Unsupported program type",
        ),
        pytest.param(CONFIGS / "invalid" / "typo.json", id="Typo"),
        pytest.param(
            CONFIGS / "invalid" / "missing_filename.json",
            id="Missing filename",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_program.json",
            id="Missing program",
        ),
    ],
)
def test_invalid_configs(file: Path):
    with pytest.raises(ConfigError):
        loaded = config.load(file)
        config.validate(loaded)


@pytest.mark.parametrize(
    ["file", "expected"],
    [
        pytest.param(
            CONFIGS / "valid" / "default.json",
            BatchConfig(
                environments=ENVIRONMENTS,
                output_dataset="ADaM",
                snapshots=SNAPSHOTS,
                deliverables={
                    "ADAM.ADSL": DELIVERABLES["ADSL"],
                    "ADAM.ADAE": DELIVERABLES["ADAE"],
                    "ADAM.ADLB": DELIVERABLES["ADLB"],
                    "ADAM.ADLBHY": DELIVERABLES["ADLBHY"],
                },
            ),
            id="Default",
        )
    ],
)
def test_valid_configs(file: Path, expected: BatchConfig):
    loaded = config.load(file)
    config.validate(loaded)
    assert loaded == expected


@pytest.mark.parametrize(
    ["file", "expected"],
    [
        pytest.param(
            CONFIGS / "valid" / "default.json",
            "ad71562850c6569d96177cb5ed206172",
            id="Default",
        ),
        pytest.param(
            CONFIGS / "valid" / "condensed.json",
            "ad71562850c6569d96177cb5ed206172",
            id="No formatting",
        ),
        pytest.param(
            CONFIGS / "valid" / "reordered.json",
            "ad71562850c6569d96177cb5ed206172",
            id="Reordered keys",
        ),
    ],
)
def test_config_version(file: Path, expected: str):
    assert config.version(file) == expected


@pytest.mark.parametrize(
    ["deliverables", "environments", "snapshots", "expected"],
    [
        pytest.param(
            {
                "ADAM.ADSL": DELIVERABLES["ADSL"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            [RESOLVED_DELIVERABLES["ADSL"]],
            id="Input to Output",
        ),
        pytest.param(
            {
                "TEST.TEST1": DELIVERABLES["TEST1"],
                "TEST.TEST2": DELIVERABLES["TEST2"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            [RESOLVED_DELIVERABLES["TEST1"], RESOLVED_DELIVERABLES["TEST2"]],
            id="Output to Output",
        ),
        pytest.param(
            {
                "ADAM.ADAE": DELIVERABLES["ADAE"],
                "ADAM.ADSL": DELIVERABLES["ADSL"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            [RESOLVED_DELIVERABLES["ADSL"], RESOLVED_DELIVERABLES["ADAE"]],
            id="Multiple",
        ),
    ],
)
def test_resolve_dependencies(
    deliverables: Mapping[str, Deliverable],
    environments: Mapping[str, EnvironmentConfig],
    snapshots: Mapping[str, ResolvedSnapshotConfig],
    expected: Sequence[ResolvedDeliverable],
):
    actual = config.resolve_dependencies(deliverables, environments, snapshots)
    assert actual == expected


@pytest.mark.parametrize(
    ["items", "registry", "expected"],
    [
        pytest.param(
            {"ADAM.ADSL"},
            {"ADAM.ADSL": DELIVERABLES["ADSL"]},
            {"ADAM.ADSL"},
            id="Base case",
        ),
        pytest.param(
            {"ADAM.ADAE"},
            {
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "TEST.TEST1": DELIVERABLES["TEST1"],
                "ADAM.ADAE": DELIVERABLES["ADAE"],
            },
            {"ADAM.ADSL", "ADAM.ADAE"},
            id="Depth=1",
        ),
        pytest.param(
            {"ADAM.ADLBHY"},
            {
                "ADAM.ADLBHY": DELIVERABLES["ADLBHY"],
                "ADAM.ADLB": DELIVERABLES["ADLB"],
                "ADAM.ADSL": DELIVERABLES["ADSL"],
            },
            {"ADAM.ADSL", "ADAM.ADLB", "ADAM.ADLBHY"},
            id="Depth>1",
        ),
        pytest.param(
            {"ADAM.ADLB", "ADAM.ADLBHY"},
            {
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "ADAM.ADLB": DELIVERABLES["ADLB"],
                "TEST.TEST1": DELIVERABLES["TEST1"],
                "ADAM.ADLBHY": DELIVERABLES["ADLBHY"],
            },
            {
                "ADAM.ADSL",
                "ADAM.ADLB",
                "ADAM.ADLBHY",
            },
            id="Multiple",
        ),
    ],
)
def test_expand(
    items: set[str],
    registry: Mapping[str, Deliverable],
    expected: set[str],
):
    actual = config.expand(items, registry)
    assert actual == expected


@pytest.mark.parametrize(
    ["deliverables", "environments", "snapshots", "subset", "expected"],
    [
        pytest.param(
            {
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "ADAM.ADLB": DELIVERABLES["ADLB"],
                "ADAM.ADAE": DELIVERABLES["ADAE"],
                "ADAM.ADLBHY": DELIVERABLES["ADLBHY"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            ["ADAM.ADAE"],
            [
                RESOLVED_DELIVERABLES["ADSL"],
                RESOLVED_DELIVERABLES["ADAE"],
            ],
            id="Single",
        ),
        pytest.param(
            {
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "ADAM.ADLB": DELIVERABLES["ADLB"],
                "ADAM.ADAE": DELIVERABLES["ADAE"],
                "ADAM.ADLBHY": DELIVERABLES["ADLBHY"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            ["ADAM.ADLB", "ADAM.ADLBHY"],
            [
                RESOLVED_DELIVERABLES["ADSL"],
                RESOLVED_DELIVERABLES["ADLB"],
                RESOLVED_DELIVERABLES["ADLBHY"],
            ],
            id="Multiple",
        ),
    ],
)
def test_resolve_dependencies_subsets(
    deliverables: Mapping[str, Deliverable],
    environments: Mapping[str, EnvironmentConfig],
    snapshots: Mapping[str, ResolvedSnapshotConfig],
    subset: Collection[str],
    expected: Sequence[ResolvedDeliverable],
):
    actual = config.resolve_dependencies(deliverables, environments, snapshots, subset)
    assert actual == expected
