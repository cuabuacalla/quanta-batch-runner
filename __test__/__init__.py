from collections.abc import MutableMapping
from pathlib import Path

from quanta.types_ import (
    Deliverable,
    DominoDataset,
    InputDeliverable,
    OutputDeliverable,
    ResolvedDeliverable,
    ResolvedSnapshotConfig,
    SnapshotConfig,
)

TEST_DATA = Path(__file__).parent / "data"

# Predefining objects for reuse so that parameterize lists don't get unwieldy
ENVIRONMENTS = {
    ".py": "6862e3ab18cd5d5cbd36a1fd",
    ".sas": "6862e3ab18cd5d5cbd36a1fd",
    ".R": "6862e3ab18cd5d5cbd36a1fd",
}
SNAPSHOTS = {
    "SDTM": SnapshotConfig(dataset="SDTM", tag="SDTM_20250812"),
    "Rpkgs": SnapshotConfig(dataset="Rpackages", tag="RELEASE_20251020"),
}
DELIVERABLES = {
    "DM": Deliverable(
        group="SDTM",
        name="DM",
        filename=Path("dm.xpt"),
        snapshots=["SDTM"],
        program=Path("delete"),
    ),
    "AE": Deliverable(
        group="SDTM",
        name="AE",
        filename=Path("ae.xpt"),
        snapshots=["SDTM"],
        program=Path("delete"),
    ),
    "LB": Deliverable(
        group="SDTM",
        name="LB",
        filename=Path("lb.xpt"),
        snapshots=["SDTM"],
        program=Path("delete"),
    ),
    "ADSL": Deliverable(
        group="ADAM",
        name="ADSL",
        filename=Path("adsl.parquet"),
        program=Path("adsl.R"),
        snapshots=("SDTM", "Rpkgs"),
    ),
    "ADAE": Deliverable(
        group="ADAM",
        name="ADAE",
        filename=Path("adae.sas7bdat"),
        program=Path("adae.sas"),
        depends=("ADAM.ADSL",),
        snapshots=("SDTM",),
    ),
    "ADLB": Deliverable(
        group="ADAM",
        name="ADLB",
        filename=Path("adlb.sas7bdat"),
        program=Path("adlb.sas"),
        depends=("ADAM.ADSL",),
        snapshots=("SDTM",),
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

RESOLVED_SNAPSHOTS = {
    "SDTM": ResolvedSnapshotConfig(
        dataset=DominoDataset(name="SDTM", id="abcdef123456"), version=1
    )
}
RESOLVED_DELIVERABLES: MutableMapping[str, ResolvedDeliverable] = {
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
