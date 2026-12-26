"""The Python build's ground link logs an algorithm's telemetry as entries and logs only what was written."""

from typing import NamedTuple

import numpy as np

from fsw.python.cdh.ground_link import GroundLink


class Telemetry(NamedTuple):
    """A telemetry tuple.

    Attributes:
        mode: the mode.
        position: the position.
    """

    mode: str
    position: np.ndarray


def test_a_step_that_wrote_no_telemetry_logs_nothing() -> None:
    """A `None` tuple adds no entry; one written tuple adds one, tagged with the tick's time."""
    link = GroundLink({})

    link.log("instance", None, 1)
    link.log("instance", Telemetry("running", np.zeros(3)), 2)

    [(channels, t_ns, values)] = link.telemetry()
    assert channels == ("instance.mode", "instance.position")
    assert t_ns == 2
    assert values[0] == "running"
    np.testing.assert_array_equal(values[1], np.zeros(3))
