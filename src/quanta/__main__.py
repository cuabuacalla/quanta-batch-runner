import argparse
import logging
import os
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .domino_ import Domino

logging.basicConfig()


@dataclass(frozen=True, kw_only=True)
class Args:
    level: ProgramLevel
    deliverables: Collection[str] = field(default_factory=list[str])


def arguments() -> Args:
    parser = argparse.ArgumentParser(description="Execute batch run using Domino Flows")
    parser.add_argument(
        "deliverables",
        type=list[str],
        nargs="*",
        help="Optional subset of deliverables to run",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=["INFO", "DEBUG"],
        default="INFO",
        help="Log level for the runner script, NOT the workflow jobs themselves",
    )
    parser.add_argument(
        "--config-file",
        type=Path,
        default=Path("batch.json"),
        help="Path to the configuration file to use for the batch run",
    )
    parser.add_argument(
        "--level",
        type=ProgramLevel,
        default=ProgramLevel.STAGE,
        help="The execution level of the batch run",
    )
    args = parser.parse_args()
    return Args(**vars(args))


def main():
    args = arguments()
    batch_config = config.load(args.config_file)
    domino = Domino(
        os.environ["DOMINO_PROJECT_OWNER"],
        os.environ["DOMINO_PROJECT_NAME"],
    )

    resolved = config.resolve(domino, batch_config)


if __name__ == "__main__":
    main()
