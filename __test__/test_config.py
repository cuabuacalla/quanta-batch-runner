from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path

import pytest

from quanta import config
from quanta.config import (
    BatchConfig,
    ConfigError,
    Deliverable,
    DependencyNotFoundError,
    DominoDataset,
    InputDeliverable,
    MissingEnvironmentError,
    OutputDeliverable,
    ResolvedDeliverables,
    ResolvedSnapshotConfig,
    SnapshotConfig,
)
from quanta.util import ErrorT

from . import TEST_DATA

CONFIGS = TEST_DATA / "configs"


@pytest.mark.parametrize(
    ["file", "error"],
    [
        pytest.param(
            CONFIGS / "invalid" / "empty.json", ConfigError, id="Empty config"
        ),
        pytest.param(
            CONFIGS / "invalid" / "missing_output.json",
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
    ],
)
def test_invalid_configs(file: Path, error: type[ErrorT]):
    with pytest.raises(error):
        loaded = config.load(file)
        loaded.validate()


# Predefining objects for reuse so that parameterize lists don't get unwieldy
ENVIRONMENTS = {
    ".py": "6862e3ab18cd5d5cbd36a1fd",
    ".sas": "6862e3ab18cd5d5cbd36a1fd",
    ".R": "6862e3ab18cd5d5cbd36a1fd",
}
SNAPSHOTS = {"SDTM": SnapshotConfig(dataset="SDTM", tag="20250812")}
DELIVERABLES = {
    "DM": Deliverable(
        group="SDTM",
        name="DM",
        filename=Path("dm.xpt"),
        snapshot="SDTM",
    ),
    "AE": Deliverable(
        group="SDTM",
        name="AE",
        filename=Path("ae.xpt"),
        snapshot="SDTM",
    ),
    "LB": Deliverable(
        group="SDTM",
        name="LB",
        filename=Path("lb.xpt"),
        snapshot="SDTM",
    ),
    "ADSL": Deliverable(
        group="ADAM",
        name="ADSL",
        filename=Path("adsl.sas7bdat"),
        program=Path("adsl.sas"),
        depends=("SDTM.DM",),
    ),
    "ADAE": Deliverable(
        group="ADAM",
        name="ADAE",
        filename=Path("adae.sas7bdat"),
        program=Path("adae.sas"),
        depends=("ADAM.ADSL", "SDTM.AE"),
    ),
    "ADLB": Deliverable(
        group="ADAM",
        name="ADLB",
        filename=Path("adlb.sas7bdat"),
        program=Path("adlb.sas"),
        depends=("ADAM.ADSL", "SDTM.LB"),
    ),
    "ADLBHY": Deliverable(
        group="ADAM",
        name="ADLBHY",
        filename=Path("adlbhy.sas7bdat"),
        program=Path("adlbhy.sas"),
        depends=("ADAM.ADLB",),
    ),
    "TEST1": Deliverable(
        group="TEST",
        name="TEST1",
        filename=Path("test1.csv"),
        program=Path("test1.py"),
        depends=("SDTM.DM",),
    ),
    "TEST2": Deliverable(
        group="TEST",
        name="TEST2",
        filename=Path("test2.csv"),
        program=Path("test2.py"),
        depends=("TEST.TEST1",),
    ),
}


@pytest.mark.parametrize(
    ["inputs", "expected"],
    [
        pytest.param(
            [DELIVERABLES["ADSL"], DELIVERABLES["DM"]],
            [DELIVERABLES["DM"], DELIVERABLES["ADSL"]],
            id="Simple",
        ),
        pytest.param(
            [DELIVERABLES["TEST1"], DELIVERABLES["TEST2"], DELIVERABLES["DM"]],
            [
                DELIVERABLES["DM"],
                DELIVERABLES["TEST1"],
                DELIVERABLES["TEST2"],
            ],
            id="Transient",
        ),
        pytest.param(
            [
                DELIVERABLES["ADSL"],
                DELIVERABLES["DM"],
                DELIVERABLES["ADLBHY"],
                DELIVERABLES["ADLB"],
                DELIVERABLES["LB"],
            ],
            [
                DELIVERABLES["DM"],
                DELIVERABLES["LB"],
                DELIVERABLES["ADSL"],
                DELIVERABLES["ADLB"],
                DELIVERABLES["ADLBHY"],
            ],
            id="Complex",
        ),
    ],
)
def test_deliverable_ordering(
    inputs: Sequence[Deliverable], expected: Sequence[Deliverable]
):
    actual = sorted(inputs)
    assert actual == expected


@pytest.mark.parametrize(
    ["file", "expected"],
    [
        pytest.param(
            CONFIGS / "valid" / "default.json",
            BatchConfig(
                environments=ENVIRONMENTS,
                output_dataset="ADaM",
                snapshots=SNAPSHOTS,
                deliverables=[
                    DELIVERABLES["DM"],
                    DELIVERABLES["AE"],
                    DELIVERABLES["LB"],
                    DELIVERABLES["ADSL"],
                    DELIVERABLES["ADAE"],
                    DELIVERABLES["ADLB"],
                    DELIVERABLES["ADLBHY"],
                ],
            ),
            id="Default",
        )
    ],
)
def test_valid_configs(file: Path, expected: BatchConfig):
    loaded = config.load(file)
    loaded.validate()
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


# Predefining objects for reuse so that parameterize lists don't get unwieldy
RESOLVED_SNAPSHOTS = {
    "SDTM": ResolvedSnapshotConfig(
        dataset=DominoDataset(name="SDTM", id="abcdef123456"), version=1
    )
}
RESOLVED_DELIVERABLES = {
    "DM": InputDeliverable(
        name="DM",
        group="SDTM",
        filename=Path("dm.xpt"),
        snapshot=RESOLVED_SNAPSHOTS["SDTM"],
    ),
    "AE": InputDeliverable(
        name="AE",
        group="SDTM",
        filename=Path("ae.xpt"),
        snapshot=RESOLVED_SNAPSHOTS["SDTM"],
    ),
    "LB": InputDeliverable(
        name="LB",
        group="SDTM",
        filename=Path("lb.xpt"),
        snapshot=RESOLVED_SNAPSHOTS["SDTM"],
    ),
}
RESOLVED_DELIVERABLES["ADSL"] = OutputDeliverable(
    name="ADSL",
    group="ADAM",
    filename=Path("adsl.sas7bdat"),
    command="sas main/pgm/adsl.sas",
    environment="6862e3ab18cd5d5cbd36a1fd",
    depends=[RESOLVED_DELIVERABLES["DM"]],
)
RESOLVED_DELIVERABLES["ADAE"] = OutputDeliverable(
    name="ADAE",
    group="ADAM",
    filename=Path("adae.sas7bdat"),
    command="sas main/pgm/adae.sas",
    environment="6862e3ab18cd5d5cbd36a1fd",
    depends=[RESOLVED_DELIVERABLES["ADSL"], RESOLVED_DELIVERABLES["AE"]],
)
RESOLVED_DELIVERABLES["TEST1"] = OutputDeliverable(
    name="TEST1",
    group="TEST",
    filename=Path("test1.csv"),
    command="python main/pgm/test1.py",
    environment="6862e3ab18cd5d5cbd36a1fd",
    depends=[RESOLVED_DELIVERABLES["DM"]],
)
RESOLVED_DELIVERABLES["TEST2"] = OutputDeliverable(
    name="TEST2",
    group="TEST",
    filename=Path("test2.csv"),
    command="python main/pgm/test2.py",
    environment="6862e3ab18cd5d5cbd36a1fd",
    depends=[RESOLVED_DELIVERABLES["TEST1"]],
)
RESOLVED_DELIVERABLES["ADLB"] = OutputDeliverable(
    name="ADLB",
    group="ADAM",
    filename=Path("adlb.sas7bdat"),
    command="sas main/pgm/adlb.sas",
    environment="6862e3ab18cd5d5cbd36a1fd",
    depends=[RESOLVED_DELIVERABLES["ADSL"], RESOLVED_DELIVERABLES["LB"]],
)
RESOLVED_DELIVERABLES["ADLBHY"] = OutputDeliverable(
    name="ADLBHY",
    group="ADAM",
    filename=Path("adlbhy.sas7bdat"),
    command="sas main/pgm/adlbhy.sas",
    environment="6862e3ab18cd5d5cbd36a1fd",
    depends=[RESOLVED_DELIVERABLES["ADLB"]],
)


@pytest.mark.parametrize(
    ["deliverables", "environments", "snapshots", "expected"],
    [
        pytest.param(
            [DELIVERABLES["DM"], DELIVERABLES["ADSL"]],
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            ResolvedDeliverables(
                [RESOLVED_DELIVERABLES["DM"]],
                [RESOLVED_DELIVERABLES["ADSL"]],
            ),
            id="Input to Output",
        ),
        pytest.param(
            [DELIVERABLES["DM"], DELIVERABLES["TEST1"], DELIVERABLES["TEST2"]],
            ENVIRONMENTS,
            RESOLVED_SNAPSHOTS,
            ResolvedDeliverables(
                [RESOLVED_DELIVERABLES["DM"]],
                [RESOLVED_DELIVERABLES["TEST1"], RESOLVED_DELIVERABLES["TEST2"]],
            ),
            id="Output to Output",
        ),
        pytest.param(
            [
                DELIVERABLES["DM"],
                DELIVERABLES["AE"],
                DELIVERABLES["ADSL"],
                DELIVERABLES["ADAE"],
            ],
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
    deliverables: Iterable[Deliverable],
    environments: Mapping[str, str],
    snapshots: Mapping[str, ResolvedSnapshotConfig],
    expected: ResolvedDeliverables,
):
    actual = config.resolve_dependencies(deliverables, environments, snapshots)
    assert actual == expected


@pytest.mark.parametrize(
    ["items", "registry", "expected"],
    [
        pytest.param(
            {DELIVERABLES["DM"]},
            {"SDTM.DM": DELIVERABLES["DM"]},
            {DELIVERABLES["DM"]},
            id="Base case",
        ),
        pytest.param(
            {DELIVERABLES["ADSL"]},
            {
                "SDTM.DM": DELIVERABLES["DM"],
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "TEST.TEST1": DELIVERABLES["TEST1"],
            },
            {DELIVERABLES["DM"], DELIVERABLES["ADSL"]},
            id="Depth=1",
        ),
        pytest.param(
            {DELIVERABLES["TEST2"]},
            {
                "SDTM.DM": DELIVERABLES["DM"],
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "TEST.TEST1": DELIVERABLES["TEST1"],
                "TEST.TEST2": DELIVERABLES["TEST2"],
            },
            {DELIVERABLES["DM"], DELIVERABLES["TEST1"], DELIVERABLES["TEST2"]},
            id="Depth>1",
        ),
        pytest.param(
            {DELIVERABLES["ADLB"], DELIVERABLES["ADLBHY"]},
            {
                "SDTM.DM": DELIVERABLES["DM"],
                "ADAM.ADSL": DELIVERABLES["ADSL"],
                "SDTM.LB": DELIVERABLES["LB"],
                "ADAM.ADLB": DELIVERABLES["ADLB"],
                "TEST.TEST1": DELIVERABLES["TEST1"],
            },
            {
                DELIVERABLES["DM"],
                DELIVERABLES["LB"],
                DELIVERABLES["ADSL"],
                DELIVERABLES["ADLB"],
                DELIVERABLES["ADLBHY"],
            },
            id="Multiple",
        ),
    ],
)
def test_expand(
    items: set[Deliverable],
    registry: Mapping[str, Deliverable],
    expected: set[Deliverable],
):
    actual = config.expand(items, registry)
    assert actual == expected


@pytest.mark.parametrize(
    ["deliverables", "environments", "snapshots", "subset", "expected"],
    [
        pytest.param(
            [
                DELIVERABLES["DM"],
                DELIVERABLES["AE"],
                DELIVERABLES["LB"],
                DELIVERABLES["ADSL"],
                DELIVERABLES["ADAE"],
                DELIVERABLES["ADLB"],
                DELIVERABLES["ADLBHY"],
            ],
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
            [
                DELIVERABLES["DM"],
                DELIVERABLES["AE"],
                DELIVERABLES["LB"],
                DELIVERABLES["ADSL"],
                DELIVERABLES["ADAE"],
                DELIVERABLES["ADLB"],
                DELIVERABLES["ADLBHY"],
            ],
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
    deliverables: Iterable[Deliverable],
    environments: Mapping[str, str],
    snapshots: Mapping[str, ResolvedSnapshotConfig],
    subset: Collection[str],
    expected: ResolvedDeliverables,
):
    actual = config.resolve_dependencies(deliverables, environments, snapshots, subset)
    assert actual == expected
