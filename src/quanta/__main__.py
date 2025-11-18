import argparse
import hashlib
import itertools
import logging
import os
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from flytekit import Config, FlyteContextManager, FlyteRemote, Workflow
from flytekit.exceptions.user import FlyteEntityNotExistException
from frozendict.monkeypatch import patchOrUnpatchAll

from . import config, flows
from .domino_ import Domino
from .types_ import ConfigError, ProgramLevel
from .util import trap

log = logging.getLogger()

# Shut up various loggers (mainly for debug mode)
disabled_loggers = ["urllib3", "keyring.backend", "asyncio", "root"]
for _name in disabled_loggers:
    logging.getLogger(_name).propagate = False

# Unpatch the frozendict json encoder that gets automatically loaded and patched via Domino client import
# Otherwise, this causes errors in mashumaro when Flyte tries to serialize dataclasses (such as for artifact export)
# Set warn to false since we're undoing the monkeypatching
patchOrUnpatchAll(patch=False, warn=False)

LogLevel = Literal["INFO", "DEBUG"]


EXAMPLES = r"""
EXAMPLES:

Execute a full run:
    batch

Execute a subset of deliverables:
    batch --subset ADAM.ADLB ADAM.ADLBHY
    batch --subset ADAM.ADLB,ADAM.ADLBHY

Execute a run using a different config file:
    batch --config /path/to/config.json

Enable debug logging for the runner script:
    batch --log-level DEBUG
"""


class CustomFormatter(
    argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter
):
    """Composite formatter class that prints arg defaults and doesn't format the descriptions/epilog text"""


@dataclass(frozen=True, kw_only=True)
class Args:
    log_level: LogLevel
    config: Path
    level: ProgramLevel = ProgramLevel.PROD
    subset: Collection[str] = field(default_factory=tuple[str])
    "Can be either a list of 1 CSV string, or a regular multiple-item list"


def arguments(source: Sequence[str] | None = None) -> Args:
    parser = argparse.ArgumentParser(
        description="Execute batch run using Domino Flows",
        formatter_class=CustomFormatter,
        epilog=EXAMPLES,
    )
    parser.add_argument(
        "--subset",
        type=str,
        nargs="+",
        default=(),
        help="Optional subset of deliverables to run. Can be passed as a single comma-separated string or multiple space-delimited strings. Omit to run all deliverables specified in the config file",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=LogLevel.__args__,
        default="INFO",
        help="Set the logging level for the runner script. NOTE: This does NOT affect the log level of the workflow jobs themselves",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("/mnt/code/batch.json"),
        help="Path to the configuration file to use for the batch run",
    )
    args = parser.parse_args(source)
    return Args(**vars(args))


@trap(ConfigError, logger=log, __exit=True)
def main():
    args = arguments()
    logging.basicConfig(level=args.log_level)
    batch_config = config.load(args.config)
    config.validate(batch_config)
    domino = Domino(
        os.environ["DOMINO_PROJECT_OWNER"],
        os.environ["DOMINO_PROJECT_NAME"],
    )

    subset = parse_subset(args.subset)
    resolved = config.resolve(domino, batch_config, subset)

    remote = FlyteRemote(
        config=Config.auto(),
        default_domain="development",  # Value that pyflyte uses, no idea where it gets it from
        default_project=os.environ["FLYTE_DEFAULT_PROJECT"],
    )
    # Must create, register, & execute inside remote context in order for artifact exports to work
    # Otherwise, any file inputs (like the export script used) don't get uploaded and are nonexistent at runtime
    with FlyteContextManager.with_context(remote.context.new_builder()):
        workflow_name = name(args.level, subset)
        workflow_version = config.version(args.config)
        try:
            log.debug(
                "Looking for existing workflow name %r@%r",
                workflow_name,
                workflow_version,
            )
            remote_workflow = remote.fetch_workflow(
                name=workflow_name, version=workflow_version
            )
            log.debug(
                "Found existing workflow for %r@%r", workflow_name, workflow_version
            )
        except FlyteEntityNotExistException:
            log.debug(
                "No existing workflow found for %r@%r, creating new workflow",
                workflow_name,
                workflow_version,
            )
            workflow = flows.create_workflow(workflow_name, args.level, resolved)
            log.debug("Registering workflow %r@%r", workflow_name, workflow_version)
            remote_workflow = remote.register_workflow(
                workflow, version=workflow_version
            )
        submitted = remote.execute(remote_workflow, {})
    _separator = "-" * 20
    print(
        f"""
{_separator}
View workflow progress at:
{submitted.execution_url}
{_separator}"""
    )


def parse_subset(subset: Collection[str]) -> Collection[str]:
    """
    Normalizes the `Args.subset` field into a regular list of strings

    Since we allow users to pass in a single CSV string it may need to be split
    """
    # Add `if item` conditional to comprehension to filter out empty strings
    groups = (item.split(",") for item in subset if item)
    chained = itertools.chain.from_iterable(groups)
    return list(chained)


def name(level: ProgramLevel, subset: Collection[str]) -> str:
    """
    Generates a UI-safe name for the workflow based on the runtime values

    The workflow name cannot have `,` in it for instance as this causes errors in the Domino API when populating the page.

    The name is comprised of the batch run level (i.e. `stage` or `prod`) and the type of batch run (subset or all deliverables).
    If a subset is defined, the name includes the list of deliverables specified, otherwise `full` is used
    """
    items = f"[{'_'.join(sorted(subset))}]"
    return f"{level}:{items if subset else 'full'}"


def version(config_file: Path, workflow: Workflow) -> str:
    """
    Produces a consistent version string for a config/workflow combination

    Versioning the workflow in addition to the config is needed due to some weird edge cases,
    which are complicated by the fact that you cannot overwrite or delete existing objects in Flyte.
    """

    config_version = config.version(config_file)
    workflow_version = flows.version(workflow)
    combined = hashlib.md5(f"{config_version}{workflow_version}".encode()).hexdigest()
    log.debug("Combined version: %s", combined)
    return combined


if __name__ == "__main__":
    main()
