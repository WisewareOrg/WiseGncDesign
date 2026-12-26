"""The type of a generated FPP tuple, whose fields are known only once the contract is read."""

from typing import Protocol

import numpy as np

FppValue = float | int | str | np.ndarray
"""A generated tuple's field: a scalar, an enum constant's name or an array."""


class FppTuple(Protocol):
    """A generated tuple: its fields by position and by name."""

    _fields: tuple[str, ...]

    def __getitem__(self, index: int) -> FppValue:
        """The field at a position.

        Args:
            index: the field's position, as in `_fields`.

        Returns:
            The field's value.
        """

    def __getattr__(self, name: str) -> FppValue:
        """The field of a name.

        Args:
            name: the field's name, one of `_fields`.

        Returns:
            The field's value.
        """
