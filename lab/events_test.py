"""The deployment's events through the ground station: each frame's events down, and the ground's record of them.

The commands are F´'s own `cmdDisp.CMD_NO_OP` and `cmdDisp.CMD_TEST_CMD_1`, and the boot's event is the
framework version's, which every deployment has. Skipped without the deployment `just fsw` builds.
"""

from typing import Any, NamedTuple

import numpy as np
import pytest

from conftest import FIRST, WiredCopy
from fsw.codegen.deployment import tick_period
from ground.procedures import Ground

NS = 1_000_000_000
"""ns per s."""

VERSION = "version.FrameworkVersion"
"""F´'s framework version event, which boot writes."""

FLOAT32_MAX = float(np.finfo(np.float32).max)
"""The greatest F32."""

LONGEST_TEXT = "x" * 40
"""The longest text `CMD_NO_OP_STRING` takes."""


class Raised(NamedTuple):
    """A command and what its frame downlinks.

    Attributes:
        label: the row's name.
        command: the command uplinked.
        args: its arguments.
        names: the names of the events it raises, in order.
        event_name: the name of one of them.
        text: that one's text.
    """

    label: str
    command: str
    args: dict[str, Any]
    names: list[str]
    event_name: str
    text: str


COMMANDS = [
    Raised(
        "no_op",
        "cmdDisp.CMD_NO_OP",
        {},
        ["cmdDisp.OpCodeDispatched", "cmdDisp.NoOpReceived", "cmdDisp.OpCodeCompleted"],
        "cmdDisp.NoOpReceived",
        "Received a NO-OP command",
    ),
    Raised(
        "test_cmd_1",
        "cmdDisp.CMD_TEST_CMD_1",
        {"arg1": -3, "arg2": 1.5, "arg3": 7},
        ["cmdDisp.OpCodeDispatched", "cmdDisp.TestCmd1Args", "cmdDisp.OpCodeCompleted"],
        "cmdDisp.TestCmd1Args",
        "TEST_CMD_1 args: I32: -3, F32: 1.500000, U8: 7",
    ),
    Raised(
        "test_cmd_1_least",
        "cmdDisp.CMD_TEST_CMD_1",
        {"arg1": -(2**31), "arg2": -FLOAT32_MAX, "arg3": 0},
        ["cmdDisp.OpCodeDispatched", "cmdDisp.TestCmd1Args", "cmdDisp.OpCodeCompleted"],
        "cmdDisp.TestCmd1Args",
        f"TEST_CMD_1 args: I32: {-(2**31)}, F32: {-FLOAT32_MAX:f}, U8: 0",
    ),
    Raised(
        "test_cmd_1_greatest",
        "cmdDisp.CMD_TEST_CMD_1",
        {"arg1": 2**31 - 1, "arg2": FLOAT32_MAX, "arg3": 255},
        ["cmdDisp.OpCodeDispatched", "cmdDisp.TestCmd1Args", "cmdDisp.OpCodeCompleted"],
        "cmdDisp.TestCmd1Args",
        f"TEST_CMD_1 args: I32: {2**31 - 1}, F32: {FLOAT32_MAX:f}, U8: 255",
    ),
    Raised(
        "no_op_string_empty",
        "cmdDisp.CMD_NO_OP_STRING",
        {"arg1": ""},
        ["cmdDisp.OpCodeDispatched", "cmdDisp.NoOpStringReceived", "cmdDisp.OpCodeCompleted"],
        "cmdDisp.NoOpStringReceived",
        "Received a NO-OP string=",
    ),
    Raised(
        "no_op_string_longest",
        "cmdDisp.CMD_NO_OP_STRING",
        {"arg1": LONGEST_TEXT},
        ["cmdDisp.OpCodeDispatched", "cmdDisp.NoOpStringReceived", "cmdDisp.OpCodeCompleted"],
        "cmdDisp.NoOpStringReceived",
        f"Received a NO-OP string={LONGEST_TEXT}",
    ),
    Raised(
        "id_filter_least",
        "events.SET_ID_FILTER",
        {"ID": 0, "idFilterEnabled": "DISABLED"},
        ["cmdDisp.OpCodeDispatched", "events.ID_FILTER_NOT_FOUND", "cmdDisp.OpCodeError"],
        "events.ID_FILTER_NOT_FOUND",
        "ID filter ID 0 not found.",
    ),
    Raised(
        "id_filter_greatest",
        "events.SET_ID_FILTER",
        {"ID": 2**32 - 1, "idFilterEnabled": "ENABLED"},
        ["cmdDisp.OpCodeDispatched", "events.ID_FILTER_ENABLED", "cmdDisp.OpCodeCompleted"],
        "events.ID_FILTER_ENABLED",
        f"ID {2**32 - 1} is filtered.",
    ),
]
"""Each command, its arguments, the names of the events it raises in order, and the name and text of one of them."""


class TestEventsDownlink:
    """The deployment's events, stepped through the ground station on it."""

    @pytest.fixture(autouse=True)
    def _wired(self, wired_copy: WiredCopy) -> None:
        """Holds the wired copy, its station, its step and its event drain.

        Args:
            wired_copy: the test's booted copy wired to the bus, with its station.
        """
        self.copy = wired_copy
        self.station = wired_copy.station
        self.step = wired_copy.step
        self.drain = wired_copy.events

    def test_the_first_frame_downlinks_boot_s_events_tagged_with_boot_s_time(self, pinned_tag: str) -> None:
        """After boot and one step, the framework version event is down with the pinned F´ tag, tagged 0.

        Args:
            pinned_tag: the F´ tag the justfile pins.
        """
        self.step(FIRST)

        version = [event for event in self.drain() if event.name == VERSION]

        assert len(version) == 1, "the first frame carries the framework version event"
        assert version[0].t_ns == 0, "the version is tagged with boot's time"
        assert pinned_tag in version[0].text, "the version is the pinned F´ tag"

    @pytest.mark.parametrize("row", COMMANDS, ids=[row.label for row in COMMANDS])
    def test_a_command_s_events_come_down_in_the_frame_that_ran_it_tagged_with_its_time(self, row: Raised) -> None:
        """A command's events are down after the step that ran it, in order, tagged with that step's time.

        Args:
            row: the command, its arguments, the events it raises and one of their texts.
        """
        self.step(FIRST)
        self.drain()
        self.station.uplink(row.command, row.args, 1)

        self.step(2 * NS)
        events = self.drain()

        raised = [event for event in events if event.name in row.names]
        assert [event.name for event in raised] == row.names, "the command's events come down in emission order"
        assert {event.t_ns for event in raised} == {2 * NS}, "each carries the step's time"
        assert [record.text for record in raised if record.name == row.event_name] == [row.text], (
            "its text is as F´ renders it"
        )

    def test_an_event_the_default_filter_suppresses_does_not_come_down(self) -> None:
        """Boot registers opcodes at DIAGNOSTIC, which the default filter does not admit; none comes down."""
        self.step(FIRST)

        events = self.drain()

        assert VERSION in {event.name for event in events}, (
            "the drain holds an event, so its emptiness is not the cause"
        )
        assert "DIAGNOSTIC" not in {event.severity for event in events}, "nothing the filter suppresses comes down"

    def test_a_frame_that_raises_no_event_downlinks_none(self) -> None:
        """The step after the boot's, with nothing uplinked, leaves no event to come down and repeats none."""
        self.step(FIRST)
        assert self.drain(), "the first frame downlinked events"

        self.step(2 * NS)

        assert self.drain() == [], "a frame with no event downlinks none"

    def test_the_ground_records_the_real_boot_events_in_its_datasets(self) -> None:
        """A `Ground` over the real station takes the boot's events into `events/`, the framework version at tag 0."""

        async def procedure(ground: Ground) -> None:
            """Waits tick after tick.

            Args:
                ground: the ground running it.
            """
            while True:
                await ground.sleep(1.0)

        fsw: Any = self.copy.fsw
        fsw.period_s = tick_period(self.copy.configuration)
        assert self.station.period_s == tick_period(self.copy.configuration), (
            "the station reports the deployment's period"
        )
        ground = Ground(procedure, self.station, dict, lambda: None)
        ground.Reset(0)
        self.step(FIRST)
        ground.UpdateState(FIRST)

        datasets = ground.telemetry_datasets()

        assert "events/name" in datasets, "the ground recorded events"
        names = datasets["events/name"][0].tolist()
        assert VERSION in names, "the boot's version event is recorded"
        assert datasets["events/t_s"][0][names.index(VERSION)] == 0.0, "at boot's time"
