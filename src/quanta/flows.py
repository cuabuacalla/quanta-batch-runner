import hashlib
import json
import logging
from collections.abc import Collection, Mapping
from datetime import timedelta
from typing import Any, TypeVar

from flytekit import FlyteFile, Workflow
from flytekit.core.node import Node
from flytekitplugins.domino.artifact import (
    DATA,
    EXPORT_ARTIFACT_TO_DATASET_WORKFLOW_SCRIPT_PATH,
    LAUNCH_EXPORT_ARTIFACT_SCRIPT_PATH,
    LAUNCH_EXPORT_ARTIFACT_TO_DATASET_TASK_NAME,
    Artifact,
    ExportArtifactArguments,
    ExportArtifactToDatasetsSpec,
)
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
    ProgramLevel,
    ResolvedBatchConfig,
    ResolvedDeliverable,
    ResolvedSnapshotConfig,
    RuntimeConfig,
)
from .util import filetype, item_key

FileT = TypeVar("FileT")

log = logging.getLogger(__name__)


def job_config(
    command: str,
    artifacts_commit: str,
    environment: EnvironmentConfig | None = None,
    hardware_tier: str | None = None,
    main_repo_git_ref: GitRef | None = None,
    snapshots: Collection[ResolvedSnapshotConfig] = (),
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
    config.HardwareTierId = hardware_tier or config.HardwareTierId
    config.MainRepoGitRef = main_repo_git_ref or config.MainRepoGitRef
    # Always override snapshots field since the default is to mount *every* dataset
    config.DatasetSnapshots = [
        DatasetSnapshot(
            Id=snapshot.dataset.id, Name=snapshot.dataset.name, Version=snapshot.version
        )
        for snapshot in snapshots
    ]
    config.CommitId = artifacts_commit
    return config


def export_job(
    artifacts_commit: str,
    runtime: RuntimeConfig,
    exports: Collection[ExportArtifactToDatasetsSpec],
) -> Mapping[str, Any]:
    """
    Have to roll our own export job creation since the helper from Domino stupidly only works with the workflow decorator

    This function effectively does the exact same steps as the helper,
    it just doesn't call the task entity before returning so that it can be added to the workflow
    """
    input_defs = {
        "script": FlyteFile,
        "domino_helpers": FlyteFile,
        "kwargs": ExportArtifactArguments,
    }
    config = job_config(
        command="bash /workflow/inputs/script",
        artifacts_commit=artifacts_commit,
        environment=runtime.environment,
        hardware_tier=runtime.hardware_tier,
    )
    typed_kwargs = ExportArtifactArguments(
        spec_list=exports,  # pyright: ignore [reportArgumentType]
        use_project_defaults_for_omitted=False,
        environment_id=config.EnvironmentId,
        environment_revision_id=config.EnvironmentRevisionSpec.EnvironmentRevisionId,  # pyright: ignore [reportOptionalMemberAccess]
        hardware_tier_id=config.HardwareTierId,
        # Using none since ids are already resolved from config
        hardware_tier_name=None,
        environment_name=None,
        # These are the defaults set in the helper function
        retries=0,
        timeout=timedelta(hours=3),
    )
    input_vals = {
        "script": LAUNCH_EXPORT_ARTIFACT_SCRIPT_PATH,
        "domino_helpers": EXPORT_ARTIFACT_TO_DATASET_WORKFLOW_SCRIPT_PATH,
        "kwargs": typed_kwargs,
    }
    job = DominoJobTask(
        LAUNCH_EXPORT_ARTIFACT_TO_DATASET_TASK_NAME,
        domino_job_config=config,
        inputs=input_defs,
        cache=False,
    )
    kwargs = {"entity": job, **input_vals}
    log.debug("Export task kwargs: %s", kwargs)
    return kwargs


def batch_job(
    level: ProgramLevel,
    deliverable: ResolvedDeliverable,
    artifact: Artifact,
    registry: Mapping[str, Node],
    commit_id: str,
) -> Mapping[str, Any]:
    """Job that runs a statistical program to generate a deliverable"""

    log.debug("Generating task object for %s@%s", deliverable.filename, level)
    # Generate commands to rename files under /workflow/inputs
    rename_cmds = [
        f"mv /workflow/inputs/{item.name} /workflow/inputs/{item.filename}"
        for item in deliverable.depends
    ]
    # Need to also rename the log file output since `<name>` is already taken for the generated deliverable file
    log_file = deliverable.program.with_suffix(".log")
    rename_log = f"mv /workflow/outputs/{log_file} /workflow/outputs/log"
    program_cmd = f"{deliverable.executor} {deliverable.program}"
    all_cmds = rename_cmds + [program_cmd, rename_log]
    full_cmd = " && ".join(all_cmds)
    branch = (
        f"{level.branch}/{deliverable.name.lower()}"  # pyright: ignore[reportAttributeAccessIssue]
        if level == ProgramLevel.STAGE
        else level.branch  # pyright: ignore[reportAttributeAccessIssue]
    )
    config = job_config(
        command=full_cmd,
        artifacts_commit=commit_id,
        environment=deliverable.environment,
        main_repo_git_ref=GitRef(Type="branches", Value=branch),
        snapshots=deliverable.snapshots,
    )
    log.debug("Rendered Domino job config: %s", config)

    input_defs: dict[str, FlyteFile[Any]] = {
        item.name: filetype(item.filename) for item in deliverable.depends
    }
    log.debug("Input definitions: %s", input_defs)

    output_defs = {
        deliverable.filename.stem: artifact.File(str(deliverable.filename)),
        "log": artifact.File(str(log_file)),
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
        item.name: registry[item_key(item)].outputs[item.filename.stem]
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

    log.debug("Generating batch tasks")
    for item in config.deliverables:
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
        workflow.add_workflow_output(item.name, node.outputs[item.filename.stem])
        workflow.add_workflow_output(f"{item.name}_log", node.outputs["log"])
        nodes[key] = node

    # Add final step to export artifacts
    workflow.add_entity(
        **export_job(
            config.artifacts_commit,
            runtime=config.runtime_config,
            exports=[ExportArtifactToDatasetsSpec(results, config.output_dataset.id)],
        )
    )
    log.debug("Rendered workflow:\n %s", workflow)
    return workflow


def version(workflow: Workflow) -> str:
    """
    Returns a consistent version string for the generated workflow object.

    Similarly to `config.version`, this function serializes the task interface and configs to a JSON string,
    sorted, and hashes the result.
    """
    checksum = hashlib.md5()
    for node in workflow.nodes:
        for bind in node.bindings:
            checksum.update(bind.serialize_to_string())
        task = node.flyte_entity
        task_config_json = json.dumps(task.task_config, sort_keys=True)
        checksum.update(task_config_json.encode())
    result = checksum.hexdigest()
    log.debug("Calculated workflow version: %s", result)
    return result
