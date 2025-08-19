from pathlib import Path

import pytest

from quanta import config
from quanta.config import (
    BatchConfig,
    ConfigError,
    Deliverable,
    DependencyNotFoundError,
    MissingEnvironmentError,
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


@pytest.mark.parametrize(
    ["file", "expected"],
    [
        pytest.param(
            CONFIGS / "valid" / "default.json",
            BatchConfig(
                version="31d07091c892e436668032ef2a545311",
                environments={
                    ".py": "6862e3ab18cd5d5cbd36a1fd",
                    ".sas": "6862e3ab18cd5d5cbd36a1fd",
                    ".R": "6862e3ab18cd5d5cbd36a1fd",
                },
                output_dataset="ADaM",
                snapshots={"SDTM": SnapshotConfig(dataset="SDTM", tag="20250812")},
                deliverables=[
                    Deliverable(
                        group="SDTM",
                        name="DM",
                        filename=Path("dm.xpt"),
                        snapshot="SDTM",
                    ),
                    Deliverable(
                        group="SDTM",
                        name="AE",
                        filename=Path("ae.xpt"),
                        snapshot="SDTM",
                    ),
                    Deliverable(
                        group="SDTM",
                        name="LB",
                        filename=Path("lb.xpt"),
                        snapshot="SDTM",
                    ),
                    Deliverable(
                        group="ADAM",
                        name="ADSL",
                        filename=Path("adsl.sas7bdat"),
                        program=Path("adsl.sas"),
                        depends=["SDTM.DM"],
                    ),
                    Deliverable(
                        group="ADAM",
                        name="ADAE",
                        filename=Path("adae.sas7bdat"),
                        program=Path("adae.sas"),
                        depends=["ADAM.ADSL", "SDTM.AE"],
                    ),
                    Deliverable(
                        group="ADAM",
                        name="ADLB",
                        filename=Path("adlb.sas7bdat"),
                        program=Path("adlb.sas"),
                        depends=["ADAM.ADSL", "SDTM.LB"],
                    ),
                    Deliverable(
                        group="ADAM",
                        name="ADLBHY",
                        filename=Path("adlbhy.sas7bdat"),
                        program=Path("adlbhy.sas"),
                        depends=["ADAM.ADLB"],
                    ),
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
def test_config_version(file: Path, expected):
    assert config.version(file) == expected
