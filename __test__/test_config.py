from pathlib import Path

import pytest

from quanta import config
from quanta.config import (
    BatchConfig,
    ConfigError,
    DependencyNotFoundError,
    MissingEnvironmentError,
    ResolvedBatchConfig,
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
    ],
)
def test_invalid_configs(file: Path, error: type[ErrorT]):
    with pytest.raises(error):
        loaded = config.load(file)
        loaded.validate()
