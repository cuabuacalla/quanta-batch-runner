import hashlib
import json
import logging
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any, TypeVar

from flytekit import FlyteFile, Workflow
from flytekit.core.node import Node
from flytekitplugins.domino.artifact import DATA, Artifact
from flytekitplugins.domino.task import (
    DatasetSnapshot,
    DominoJobConfig,
    DominoJobTask,
    EnvironmentRevisionSpecification,
    EnvironmentRevisionType,
    GitRef,
)

from .types_ import (
    EnvironmentConfig,
    InputDeliverable,
    OutputDeliverable,
    ProgramLevel,
    ResolvedBatchConfig,
)
from .util import filetype, item_key

FileT = TypeVar("FileT")

log = logging.getLogger(__name__)


def job_config(
    command: str,
    artifacts_commit: str,
    environment: EnvironmentConfig | None = None,
    main_repo_git_ref: GitRef | None = None,
    snapshots: Collection[DatasetSnapshot] = (),
) -> DominoJobConfig:
    """
    Factory-like function for creating a domino job config

    Applies any custom values *after* `resolve_job_properties` has been called.
    This is due to the fact that `resolve_job_properties` straight up overwrites any values initially set in the constructor.
    Long-term it probably makes sense to have all of the necessary values defined some other way so that `resolve_job_properties` isn't needed,
    but for now this ensures the job config is what is expected.

    We could also call the `resolveJobDefaults` endpoint ourselves upfront,
    but that would also require parsing the json response into the correct args which seemed like more work.
    """
    config = DominoJobConfig(command)
    config.resolve_job_properties()
    config.EnvironmentId = environment.id if environment else config.EnvironmentId
    config.EnvironmentRevisionSpec = (
        EnvironmentRevisionSpecification(
            EnvironmentRevisionType.SomeRevision,
            environment.revision,
        )
        if environment
        else config.EnvironmentRevisionSpec
    )
    config.MainRepoGitRef = main_repo_git_ref or config.MainRepoGitRef
    # Always override snapshots field since the default is to mount *every* dataset
    config.DatasetSnapshots = snapshots  # pyright: ignore [reportAttributeAccessIssue]
    config.CommitId = artifacts_commit
    return config


def copy_job(
    level: ProgramLevel, deliverable: InputDeliverable, commit_id: str
) -> Mapping[str, Any]:
    """Simple job that just copies files from a Domino dataset snapshot into the Flyte storage so they can be consumed by downstream tasks"""
    log.debug("Generating task object to ingest %s", deliverable.filename)
    # TODO: Handle the dataset path (local or imported) earlier in the process
    # Assume imported dataset for inputs since they likely come from upstream Domino projects
    dataset_path = Path("/mnt/imported/data", deliverable.snapshot.dataset.name)
    if not dataset_path.exists():
        # If imported dataset doesn't exist then it's a project dataset
        dataset_path = Path("/mnt/data", deliverable.snapshot.dataset.name)
    file = dataset_path / level.value / "main" / "data" / deliverable.filename
    snapshot = deliverable.snapshot
    task_name = f"Copy {file.stem}"  # Have to leave out extension otherwise it messes up the display
    full_path = file.resolve().as_posix()

    config = job_config(
        # Inlining the file path as using $(cat /workflow/inputs/file_path) doesn't work in Domino
        command=f"cp {full_path} /workflow/outputs/",
        artifacts_commit=commit_id,
        snapshots=[
            DatasetSnapshot(
                Id=snapshot.dataset.id,
                Name=snapshot.dataset.name,
                Version=snapshot.version,
            )
        ],
    )
    log.debug("Rendered Domino job config: %s", config)
    job = DominoJobTask(
        name=task_name,
        domino_job_config=config,
        inputs={
            "file_path": str
        },  # Declaring the path as an input despite inlining for easier auditing
        outputs={file.stem: filetype(file)},  # pyright: ignore[reportArgumentType]
    )
    # Return the task object itself plus any input kwargs to be passed to `Workflow.add_entity`
    return {"entity": job, "file_path": full_path}


def batch_job(
    level: ProgramLevel,
    deliverable: OutputDeliverable,
    artifact: Artifact,
    registry: Mapping[str, Node],
    commit_id: str,
) -> Mapping[str, Any]:
    """Job that runs a statistical program to generate a deliverable"""

    log.debug("Generating task object for %s@%s", deliverable.filename, level)
    # Generate commands to rename files under /workflow/inputs
    rename_cmds = [
        f"mv /workflow/inputs/{item.name.lower()} /workflow/inputs/{item.filename}"
        for item in deliverable.depends
    ]
    # Need to also rename the log file output since `<name>` is already taken for the generated deliverable file
    rename_log = (
        f"mv /workflow/outputs/{deliverable.name.lower()}.log /workflow/outputs/log"
    )
    full_cmd = f"{' && '.join(rename_cmds)} && {deliverable.command} && {rename_log}"
    branch = (
        f"{level}/{deliverable.name.lower()}"
        if level == ProgramLevel.STAGE
        else str(level)
    )
    config = job_config(
        command=full_cmd,
        artifacts_commit=commit_id,
        environment=deliverable.environment,
        main_repo_git_ref=GitRef(Type="branches", Value=branch),
    )
    log.debug("Rendered Domino job config: %s", config)

    config.resolve_job_properties()
    input_defs: dict[str, FlyteFile[Any]] = {
        item.name.lower(): filetype(item.filename) for item in deliverable.depends
    }
    log.debug("Input definitions: %s", input_defs)

    output_defs = {
        deliverable.name.lower(): artifact.File(str(deliverable.filename)),
        "log": artifact.File(f"{deliverable.name.lower()}.log"),
    }
    log.debug("Output definitions: %s", output_defs)

    job = DominoJobTask(
        name=deliverable.name,
        domino_job_config=config,
        inputs=input_defs,  # pyright: ignore[reportArgumentType]
        outputs=output_defs,  # pyright: ignore[reportArgumentType]
    )
    # For each dependency, get the node and the associated output and assign to the task input
    input_vals = {
        item.name.lower(): registry[item_key(item)].outputs[item.name.lower()]
        for item in deliverable.depends
    }

    kwargs = {"entity": job, **input_vals}
    log.debug("Task kwargs: %s", kwargs)
    return kwargs


def create_workflow(
    name: str, level: ProgramLevel, config: ResolvedBatchConfig
) -> Workflow:
    log.info("Generating Flyte workflow")
    workflow = Workflow(name)

    nodes = {}
    results = Artifact(f"{name} results", type=DATA)

    log.debug("Generating copy tasks")
    for item in config.inputs:
        key = item_key(item)
        node = workflow.add_entity(**copy_job(level, item, config.artifacts_commit))
        nodes[key] = node

    log.debug("Generating batch tasks")
    for item in config.outputs:
        key = item_key(item)
        node = workflow.add_entity(
            **batch_job(
                level,
                deliverable=item,
                artifact=results,
                registry=nodes,
                commit_id=config.artifacts_commit,
            )
        )
        workflow.add_workflow_output(item.name.lower(), node.outputs[item.name.lower()])
        workflow.add_workflow_output(f"{item.name.lower()}_log", node.outputs["log"])
        nodes[key] = node

    # TODO: Add workflow artifact export when 6.1.1 available
    log.debug("Rendered workflow:\n %s", workflow)
    return workflow


def version(workflow: Workflow) -> str:
    """
    Returns a consistent version string for the generated workflow object.

    Similarly to `config.version`, this function serializes the task configs to a JSON string,
    sorted, and hashes the result.
    """
    tasks = [node.flyte_entity for node in workflow.nodes]
    configs = [task.task_config for task in tasks]
    config_strs = [json.dumps(config, sort_keys=True) for config in configs]
    config_bytes = [s.encode() for s in config_strs]
    result = hashlib.md5(b"".join(config_bytes)).hexdigest()
    log.debug("Calculated workflow version: %s", result)
    return result
