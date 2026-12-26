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


def test_a_step_that_wrote_no_telemetry_logs_nothing_and_one_that_wrote_a_tuple_logs_one_entry() -> None:
    """A `None` tuple adds no entry; one written tuple adds one, tagged with the tick's time."""
    link = GroundLink({})

    link.log("instance", None, 1)
    link.log("instance", Telemetry("running", np.zeros(3)), 2)

    entries = link.telemetry()
    assert len(entries) == 1, f"two logs, one of None, gave {len(entries)} entries, not 1"
    [(channels, t_ns, values)] = entries
    assert channels == ("instance.mode", "instance.position"), f"the entry names {channels}, not the tuple's fields"
    assert t_ns == 2, f"the entry is tagged {t_ns} ns, not the written tick's 2 ns"
    assert values[0] == "running", f"the mode logged is {values[0]!r}, not 'running'"
    np.testing.assert_array_equal(values[1], np.zeros(3), err_msg="the position logged is not the one written")
