import argparse
import logging
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path


logging.basicConfig()


@dataclass(frozen=True, kw_only=True)
class Args:
    log_level: str = "INFO"
    config_file: Path
    deliverables: Collection[str] = field(default_factory=list[str])


def arguments() -> Args:
    parser = argparse.ArgumentParser(prog="Quanta Batch Runner")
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
    args = parser.parse_args()
    return Args(**vars(args))


def main():
    args = arguments()


if __name__ == "__main__":
    main()
