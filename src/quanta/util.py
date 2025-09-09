import contextlib
import functools
import logging
import sys
from collections.abc import Collection, Mapping
from logging import Logger
from os import PathLike
from pathlib import Path
from typing import Final, Protocol, TypeVar

from flytekit import FlyteFile

log = logging.getLogger(__name__)

ErrorT = TypeVar("ErrorT", bound=Exception, covariant=True)
FileT = TypeVar("FileT")
KeyT = TypeVar("KeyT")
ValueT = TypeVar("ValueT")


class DeliverableProto(Protocol):
    name: Final[str]
    group: Final[str]
    filename: Final[Path]


def item_key(deliverable: DeliverableProto) -> str:
    """
    Generates a unique 'key' identifier for a deliverable based on the type and name,
    similar to how users would namespace referencing other deliverables in the config (i.e. `SDTM.DM`)
    """
    return f"{deliverable.group}.{deliverable.name}"


@contextlib.contextmanager
def trap(*exceptions: type[ErrorT], logger: Logger = log, __exit: bool = False):
    """
    Context manager/decorator for catching errors gracefully.
    Similar to `contextlib.suppress` but also logs the error.
    Can optionally terminate the program after logging the error.
    """
    try:
        yield
    except exceptions as error:
        logger.error(error)
        if __exit:
            sys.exit(1)


@contextlib.contextmanager
def rethrow(*exceptions: type[ErrorT], as_: type[ErrorT], message: str):
    """Context manager/decorator that allows catching 1 or more exception types and rethrowing as another exception type"""
    try:
        yield
    except exceptions as err:
        raise as_(message) from err


def filetype(path: PathLike) -> FlyteFile[FileT]:
    """Produces the `FlyteFile` type associated with the path based on the file extension"""

    @functools.cache
    def inner(suffix: str) -> FlyteFile[FileT]:
        """Inner function is decorated since we only care about the suffix not the whole path"""
        extension = suffix[1:]  # Strip `.` since `suffix` property includes it
        return FlyteFile[TypeVar(extension)]  # pyright: ignore[reportReturnType]

    return inner(Path(path).suffix)


def slice_dict(
    __dict: Mapping[KeyT, ValueT], keys: Collection[KeyT]
) -> Mapping[KeyT, ValueT]:
    """Provides slicing-like functionality for dictionaries based on a subset of keys"""
    # Passthrough unchanged if list of keys is empty
    # This is the equivalent of doing list[:]
    if not keys:
        return __dict

    return {key: value for key, value in __dict.items() if key in keys}
