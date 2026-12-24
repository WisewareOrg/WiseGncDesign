"""The Python twin of `Actuator.cpp` against the FPP model it implements."""

import numpy as np

from fsw.codegen import fpp_types
from fsw.codegen.deployment import contract_files
from fsw.codegen.fpp_model import Array, read
from fsw.mock import MOCK
from fsw.mock.actuator.actuator import Actuator


def test_the_wide_value_is_the_size_the_fpp_model_declares() -> None:
    """`mark`'s wide value has as many elements as the array type of `Actuator.fpp`'s `wide` channel."""
    fpp_types.load(MOCK)
    model = read(contract_files(contract=MOCK))
    [channel] = [c for c in model.components["MockGnc.Actuator"].channels if c.name == "wide"]
    array = model.types[channel.type]
    assert isinstance(array, Array), f"{channel.type} is {type(array).__name__}, not an array"
    declared = array.size

    wide = np.asarray(Actuator(None).mark().wide)

    assert wide.shape == (declared,), f"the twin writes shape {wide.shape}, the FPP model declares ({declared},)"
