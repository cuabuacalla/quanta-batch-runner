from collections.abc import Mapping
from pathlib import Path
from typing import Any, TypeVar

from flytekit import Workflow
from flytekit.types.file import FlyteFile
from flytekitplugins.domino.artifact import DATA, Artifact
from flytekitplugins.domino.task import (
    DatasetSnapshot,
    DominoJobConfig,
    DominoJobTask,
    GitRef,
)

csvfile = FlyteFile[TypeVar("csv")]
logfile = FlyteFile[TypeVar("log")]

AdamArtifact = Artifact(name="ADaM Datasets", type=DATA)


SDTM = Path("/mnt/data/SDTM")


def copy_job(file: Path) -> Mapping[str, Any]:
    """Simple job that just copies files from a Domino dataset snapshot into the Flyte storage so they can be consumed by downstream tasks"""
    name = f"Copy {file.stem}"
    config = DominoJobConfig(
        Command=f"cp {file.resolve().as_posix()} /workflow/outputs/",
        DatasetSnapshots=[
            DatasetSnapshot(Id="687e8dc46d01bd6b3ddc92b4", Name="SDTM", Version=2)
        ],
    )
    config.resolve_job_properties()
    job = DominoJobTask(
        name=name,
        domino_job_config=config,
        inputs={"file_path": str},
        outputs={file.stem: csvfile},
    )
    return {"entity": job, "file_path": file.resolve().as_posix()}


def adam_job(
    name: str,
    program: str,
    inputs: Mapping[str, csvfile],
    output: str,
) -> Mapping[str, Any]:
    """
    Job that runs an statistical program to generate an ADaM dataset
    The input files must first be renamed to include the file extension due to limitations with Flyte and to avoid code changes in the programs themselves
    """
    # Template mv commands to rename input files with extensions
    file_map = {file: Path(file).stem for file in inputs}
    renames = [
        f"mv /workflow/inputs/{name} /workflow/inputs/{filename}"
        for filename, name in file_map.items()
    ]
    config = DominoJobConfig(
        Command=f"{' && '.join(renames)} && python3 main/pgm/{program} && mv /workflow/outputs/{name}.log /workflow/outputs/log",
        EnvironmentId="6862e3ab18cd5d5cbd36a1fd",
        DatasetSnapshots=[],
        HardwareTierId="small-k8s",
        MainRepoGitRef=GitRef(
            "branches", "main"
        ),  # This is where we would use the stage/{name} branch for each program to avoid needing a "combined staged" branch as discussed a couple of weeks ago
    )
    config.resolve_job_properties()
    job = DominoJobTask(
        name=name,
        domino_job_config=config,
        inputs={name: csvfile for name in file_map.values()},
        outputs={
            name: AdamArtifact.File(output),
            "log": AdamArtifact.File(f"{name}.log"),
        },
    )
    return {
        "entity": job,
        **{file_map[filename]: val for filename, val in inputs.items()},
    }


def adam_flow() -> Workflow:
    """
    Flows workflow that runs a suite of ADaM programs using a snapshot of SDTM data as input
    """
    workflow = Workflow("imperative adam workflow")
    dm = workflow.add_entity(**copy_job(SDTM / "dm.csv"))
    ae = workflow.add_entity(**copy_job(SDTM / "ae.csv"))
    lb = workflow.add_entity(**copy_job(SDTM / "lb.csv"))

    adsl = workflow.add_entity(
        **adam_job(
            "adsl",
            "adsl.py",
            {
                "dm.csv": dm.outputs["dm"],
                "ae.csv": ae.outputs["ae"],
                "lb.csv": lb.outputs["lb"],
            },
            "adsl.csv",
        )
    )

    adae = workflow.add_entity(
        **adam_job(
            "adae",
            "adae.py",
            {"adsl.csv": adsl.outputs["adsl"], "ae.csv": ae.outputs["ae"]},
            "adae.csv",
        )
    )

    adlb = workflow.add_entity(
        **adam_job(
            "adlb",
            "adlb.py",
            {"adsl.csv": adsl.outputs["adsl"], "lb.csv": lb.outputs["lb"]},
            "adlb.csv",
        ),
    )

    adlbhy = workflow.add_entity(
        **adam_job(
            "adlbhy", "adlbhy.py", {"adlb.csv": adlb.outputs["adlb"]}, "adlbhy.csv"
        ),
    )

    # Insert export to Domino dataset once 6.1.1 available
    workflow.add_workflow_output("adsl", adsl.outputs["adsl"])
    workflow.add_workflow_output("adsl_log", adsl.outputs["log"])
    workflow.add_workflow_output("adae", adae.outputs["adae"])
    workflow.add_workflow_output("adae_log", adae.outputs["log"])
    workflow.add_workflow_output("adlb", adlb.outputs["adlb"])
    workflow.add_workflow_output("adlb_log", adlb.outputs["log"])
    workflow.add_workflow_output("adlbhy", adlbhy.outputs["adlbhy"])
    workflow.add_workflow_output("adlbhy_log", adlbhy.outputs["log"])

    return workflow
