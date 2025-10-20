from collections.abc import Collection, Iterable, Mapping
from pathlib import Path

import pytest

from quanta import config
from quanta.types_ import (
    BatchConfig,
    ConfigError,
    Deliverable,
    DependencyNotFoundError,
    EnvironmentConfig,
    MissingEnvironmentError,
    ResolvedDeliverables,
    ResolvedSnapshotConfig,
)
from quanta.util import ErrorT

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
    ["file", "error"],
    [
        pytest.param(
            CONFIGS / "invalid" / "empty.json", ConfigError, id="Empty config"
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_output_dataset.json",
            ConfigError,
            id="Missing output dataset",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_envs.json",
            ConfigError,
            id="Missing environments",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_snapshots.json",
            ConfigError,
            id="Missing snapshots",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_deliverables.json",
            ConfigError,
            id="Missing deliverables",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_env.json",
            MissingEnvironmentError,
            id="Missing environment mapping for file type",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_deps.json",
            DependencyNotFoundError,
            id="Missing dependency definition",
        ),
        pytest.param(
            CONFIGS / "invalid" / "unknown_executor.json",
            ConfigError,
            id="Unsupported program type",
        ),
        pytest.param(CONFIGS / "invalid" / "typo.json", ConfigError, id="Typo"),
        pytest.param(
            CONFIGS / "invalid" / "missing_filename.json",
            ConfigError,
            id="Missing filename",
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_program.json",
            ConfigError,
            id="Missing program",
        ),
    ],
)
def test_invalid_configs(file: Path, error: type[ErrorT]):
    with pytest.raises(error):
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
                    "SDTM.DM": DELIVERABLES["DM"],
                    "SDTM.AE": DELIVERABLES["AE"],
                    "SDTM.LB": DELIVERABLES["LB"],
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
            "31d07091c892e436668032ef2a545311",
            id="Default",
        ),
        pytest.param(
            CONFIGS / "valid" / "condensed.json",
            "31d07091c892e436668032ef2a545311",
            id="No formatting",
        ),
        pytest.param(
            CONFIGS / "valid" / "reordered.json",
            "31d07091c892e436668032ef2a545311",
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
                "SDTM.DM": DELIVERABLES["DM"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            ResolvedDeliverables(
                [RESOLVED_DELIVERABLES["DM"]],
                [RESOLVED_DELIVERABLES["ADSL"]],
            ),
            id="Input to Output",
        ),
        pytest.param(
            {
                "TEST.TEST1": DELIVERABLES["TEST1"],
                "SDTM.DM": DELIVERABLES["DM"],
                "TEST.TEST2": DELIVERABLES["TEST2"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            ResolvedDeliverables(
                [RESOLVED_DELIVERABLES["DM"]],
                [RESOLVED_DELIVERABLES["TEST1"], RESOLVED_DELIVERABLES["TEST2"]],
            ),
            id="Output to Output",
        ),
        pytest.param(
            {
                "ADAM.ADAE": DELIVERABLES["ADAE"],
                "SDTM.DM": DELIVERABLES["DM"],
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "SDTM.AE": DELIVERABLES["AE"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            ResolvedDeliverables(
                [RESOLVED_DELIVERABLES["DM"], RESOLVED_DELIVERABLES["AE"]],
                [RESOLVED_DELIVERABLES["ADSL"], RESOLVED_DELIVERABLES["ADAE"]],
            ),
            id="Multiple",
        ),
    ],
)
def test_resolve_dependencies(
    deliverables: Mapping[str, Deliverable],
    environments: Mapping[str, EnvironmentConfig],
    snapshots: Mapping[str, ResolvedSnapshotConfig],
    expected: ResolvedDeliverables,
):
    actual = config.resolve_dependencies(deliverables, environments, snapshots)
    assert actual == expected


@pytest.mark.parametrize(
    ["items", "registry", "expected"],
    [
        pytest.param(
            {"SDTM.DM"},
            {"SDTM.DM": DELIVERABLES["DM"]},
            {"SDTM.DM"},
            id="Base case",
        ),
        pytest.param(
            {"ADAM.ADSL"},
            {
                "SDTM.DM": DELIVERABLES["DM"],
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "TEST.TEST1": DELIVERABLES["TEST1"],
            },
            {"SDTM.DM", "ADAM.ADSL"},
            id="Depth=1",
        ),
        pytest.param(
            {"TEST.TEST2"},
            {
                "SDTM.DM": DELIVERABLES["DM"],
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "TEST.TEST1": DELIVERABLES["TEST1"],
                "TEST.TEST2": DELIVERABLES["TEST2"],
            },
            {"SDTM.DM", "TEST.TEST1", "TEST.TEST2"},
            id="Depth>1",
        ),
        pytest.param(
            {"ADAM.ADLB", "ADAM.ADLBHY"},
            {
                "SDTM.DM": DELIVERABLES["DM"],
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "SDTM.LB": DELIVERABLES["LB"],
                "ADAM.ADLB": DELIVERABLES["ADLB"],
                "TEST.TEST1": DELIVERABLES["TEST1"],
                "ADAM.ADLBHY": DELIVERABLES["ADLBHY"],
            },
            {
                "SDTM.DM",
                "SDTM.LB",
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
                "SDTM.DM": DELIVERABLES["DM"],
                "SDTM.LB": DELIVERABLES["LB"],
                "ADAM.ADAE": DELIVERABLES["ADAE"],
                "SDTM.AE": DELIVERABLES["AE"],
                "ADAM.ADLBHY": DELIVERABLES["ADLBHY"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            ["ADAM.ADAE"],
            ResolvedDeliverables(
                [RESOLVED_DELIVERABLES["DM"], RESOLVED_DELIVERABLES["AE"]],
                [
                    RESOLVED_DELIVERABLES["ADSL"],
                    RESOLVED_DELIVERABLES["ADAE"],
                ],
            ),
            id="Single",
        ),
        pytest.param(
            {
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "ADAM.ADLB": DELIVERABLES["ADLB"],
                "SDTM.DM": DELIVERABLES["DM"],
                "SDTM.LB": DELIVERABLES["LB"],
                "ADAM.ADAE": DELIVERABLES["ADAE"],
                "SDTM.AE": DELIVERABLES["AE"],
                "ADAM.ADLBHY": DELIVERABLES["ADLBHY"],
            },
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            ["ADAM.ADLB", "ADAM.ADLBHY"],
            ResolvedDeliverables(
                [RESOLVED_DELIVERABLES["DM"], RESOLVED_DELIVERABLES["LB"]],
                [
                    RESOLVED_DELIVERABLES["ADSL"],
                    RESOLVED_DELIVERABLES["ADLB"],
                    RESOLVED_DELIVERABLES["ADLBHY"],
                ],
            ),
            id="Multiple",
        ),
    ],
)
def test_resolve_dependencies_subsets(
    deliverables: Mapping[str, Deliverable],
    environments: Mapping[str, EnvironmentConfig],
    snapshots: Mapping[str, ResolvedSnapshotConfig],
    subset: Collection[str],
    expected: ResolvedDeliverables,
):
    actual = config.resolve_dependencies(deliverables, environments, snapshots, subset)
    assert actual == expected
