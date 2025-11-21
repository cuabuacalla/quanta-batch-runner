from collections.abc import MutableMapping
from pathlib import Path

from quanta.types_ import (
    Deliverable,
    DominoDataset,
    EnvironmentConfig,
    ResolvedDeliverable,
    ResolvedSnapshotConfig,
    SnapshotConfig,
)

TEST_DATA = Path(__file__).parent / "data"

# Predefining objects for reuse so that parameterize lists don't get unwieldy
ENVIRONMENTS = {
    ".py": EnvironmentConfig(id="6862e3ab18cd5d5cbd36a1fd", revision="abcdef123456"),
    ".sas": EnvironmentConfig(id="6862e3ab18cd5d5cbd36a1fd", revision="abcdef123456"),
    ".R": EnvironmentConfig(id="6862e3ab18cd5d5cbd36a1fd", revision="abcdef123456"),
}
SNAPSHOTS = {
    "SDTM": SnapshotConfig(dataset="SDTM", tag="SDTM_20250812"),
    "Rpkgs": SnapshotConfig(dataset="Rpackages", tag="RELEASE_20251020"),
}
DELIVERABLES = {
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
        depends=("ADAM.ADSL",),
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
    ),
    "Rpkgs": ResolvedSnapshotConfig(
        dataset=DominoDataset(name="Rpackages", id="123456abcdef"), version=1
    ),
}
RESOLVED_DELIVERABLES: MutableMapping[str, ResolvedDeliverable] = {
    "ADSL": ResolvedDeliverable(
        name="ADSL",
        group="ADAM",
        filename=Path("adsl.parquet"),
        program=Path("adsl.R"),
        executor="runR",
        environment=ENVIRONMENTS[".R"],
        snapshots=(RESOLVED_SNAPSHOTS["SDTM"], RESOLVED_SNAPSHOTS["Rpkgs"]),
    ),
    "TEST1": ResolvedDeliverable(
        name="TEST1",
        group="TEST",
        filename=Path("test1.csv"),
        program=Path("test1.py"),
        executor="python",
        environment=ENVIRONMENTS[".py"],
    ),
}
RESOLVED_DELIVERABLES["ADAE"] = ResolvedDeliverable(
    name="ADAE",
    group="ADAM",
    filename=Path("adae.sas7bdat"),
    program=Path("adae.sas"),
    executor="runSAS",
    environment=ENVIRONMENTS[".sas"],
    depends=(RESOLVED_DELIVERABLES["ADSL"],),
    snapshots=(RESOLVED_SNAPSHOTS["SDTM"],),
)
RESOLVED_DELIVERABLES["TEST2"] = ResolvedDeliverable(
    name="TEST2",
    group="TEST",
    filename=Path("test2.csv"),
    program=Path("qc_test2.py"),
    executor="python",
    environment=ENVIRONMENTS[".sas"],
    depends=(RESOLVED_DELIVERABLES["TEST1"],),
)
RESOLVED_DELIVERABLES["ADLB"] = ResolvedDeliverable(
    name="ADLB",
    group="ADAM",
    filename=Path("adlb.sas7bdat"),
    program=Path("adlb.sas"),
    executor="runSAS",
    environment=ENVIRONMENTS[".sas"],
    depends=(RESOLVED_DELIVERABLES["ADSL"],),
    snapshots=(RESOLVED_SNAPSHOTS["SDTM"],),
)
RESOLVED_DELIVERABLES["ADLBHY"] = ResolvedDeliverable(
    name="ADLBHY",
    group="ADAM",
    filename=Path("adlbhy.sas7bdat"),
    program=Path("adlbhy.sas"),
    executor="runSAS",
    environment=ENVIRONMENTS[".sas"],
    depends=(RESOLVED_DELIVERABLES["ADLB"],),
)
