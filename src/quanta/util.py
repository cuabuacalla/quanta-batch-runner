import contextlib
from typing import TypeVar

ErrorT = TypeVar("ErrorT", bound=Exception, covariant=True)


@contextlib.contextmanager
def rethrow(*exceptions: type[ErrorT], as_: type[ErrorT], message: str):
    """Context manager/decorator that allows catching 1 or more exception types and rethrowing as another exception type"""
    try:
        yield
    except exceptions as err:
        raise as_(message) from err
