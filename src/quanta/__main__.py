import argparse
import hashlib
import logging
import os
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from flytekit import Config, FlyteRemote, Workflow

from . import config, flows
from .domino_ import Domino
from .types_ import ConfigError, ProgramLevel
from .util import trap

log = logging.getLogger()

# Shut up various loggers (mainly for debug mode)
disabled_loggers = ["urllib3", "keyring.backend", "asyncio"]
for _name in disabled_loggers:
    logging.getLogger(_name).propagate = False


@dataclass(frozen=True, kw_only=True)
class Args:
    debug: bool
    config: Path
    level: ProgramLevel
    deliverables: Collection[str] = field(default_factory=tuple[str])


def arguments(source: Sequence[str] | None = None) -> Args:
    parser = argparse.ArgumentParser(
        description="Execute batch run using Domino Flows",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "deliverables",
        type=str,
        nargs="*",
        help="Optional subset of deliverables to run. Leave empty to run all deliverables specified in the config file",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Turn on debug logging for the runner script. NOTE: This does NOT affect the log level of the workflow jobs themselves",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("/mnt/code/batch.json"),
        help="Path to the configuration file to use for the batch run",
    )
    parser.add_argument(
        "--level",
        type=ProgramLevel,
        default=ProgramLevel.STAGE,
        help="The execution level of the batch run",
    )
    args = parser.parse_args(source)
    return Args(**vars(args))


@trap(ConfigError, logger=log, __exit=True)
def main():
    args = arguments()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO)
    batch_config = config.load(args.config)
    config.validate(batch_config)
    domino = Domino(
        os.environ["DOMINO_PROJECT_OWNER"],
        os.environ["DOMINO_PROJECT_NAME"],
    )

    resolved = config.resolve(domino, batch_config, args.deliverables)
    workflow = flows.create_workflow(name(args), args.level, resolved)

    remote = FlyteRemote(
        config=Config.auto(),
        default_domain="development",  # Value that pyflyte uses, no idea where it gets it from
        default_project=os.environ["FLYTE_DEFAULT_PROJECT"],
    )
    remote_workflow = remote.register_workflow(
        workflow, version=version(args.config, workflow)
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


def name(args: Args) -> str:
    """
    Generates a UI-safe name for the workflow based on the runtime values

    The workflow name cannot have `,` in it for instance as this causes errors in the Domino API when populating the page.

    The name is comprised of the batch run level (i.e. `stage` or `prod`) and the type of batch run (subset or all deliverables).
    If a subset is defined, the name includes the list of deliverables specified, otherwise `full` is used
    """
    items = f"[{'_'.join(sorted(args.deliverables))}]"
    return f"{args.level}:{items if args.deliverables else 'full'}"


def version(config_file: Path, workflow: Workflow) -> str:
    """
    Produces a consistent version string for a config/workflow combination

    Versioning the workflow in addition to the config is needed due to some weird edge cases,
    which are complicated by the fact that you cannot overwrite or delete existing objects in Flyte.
    """

    config_version = config.version(config_file)
    workflow_version = flows.version(workflow)
    return hashlib.md5(f"{config_version}{workflow_version}".encode()).hexdigest()


if __name__ == "__main__":
    main()
