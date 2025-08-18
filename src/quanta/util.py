import contextlib
import functools
from os import PathLike
from pathlib import Path
from typing import TypeVar

from flytekit import FlyteFile

ErrorT = TypeVar("ErrorT", bound=Exception, covariant=True)
FileT = TypeVar("FileT")


@contextlib.contextmanager
def rethrow(*exceptions: type[ErrorT], as_: type[ErrorT], message: str):
    """Context manager/decorator that allows catching 1 or more exception types and rethrowing as another exception type"""
    try:
        yield
    except exceptions as err:
        raise as_(message) from err


def flyte_file(path: PathLike) -> FlyteFile[FileT]:
    """Produces the `FlyteFile` type associated with the path based on the file extension"""

    @functools.cache
    def inner(suffix: str) -> FlyteFile[FileT]:
        """Inner function is decorated since we only care about the suffix not the whole path"""
        extension = suffix[1:]  # Strip `.` since `suffix` property includes it
        return FlyteFile[TypeVar(extension)]

    return inner(Path(path).suffix)
