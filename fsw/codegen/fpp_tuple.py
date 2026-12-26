"""The type of a generated FPP tuple, whose fields are known only once the contract is read."""

from collections.abc import Callable
from typing import Protocol

import numpy as np

FppValue = float | int | str | np.ndarray
"""A generated tuple's field: a scalar, an enum constant's name or an array."""


class FppTuple(Protocol):
    """A generated tuple: its fields by position and by name."""

    _fields: tuple[str, ...]
    __getitem__: Callable[[object, int], FppValue]
    __getattr__: Callable[[object, str], FppValue]
