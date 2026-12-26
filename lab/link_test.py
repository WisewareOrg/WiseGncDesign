"""The deployment's pins through the ground station: commands up, responses and telemetry down.

The command is F´'s own `cmdDisp.CMD_NO_OP`, and the writes are each `Svc.PassiveRateGroup`'s
health channels, which every deployment has. `TestOneStepOnMockActuation` flies the test mock's
configuration `MockActuation`. Skipped without the deployment `just fsw` builds.
"""

import math
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from conftest import FIRST, AdapterAndStation, WiredCopy
from fsw.codegen.deployment import configuration_model, fpp_files
from fsw.codegen.fpp_model import read
from fsw.mock.actuator.actuator import Actuator
from ground.fprime_station import FprimeStation

NS = 1_000_000_000
"""ns per s."""

MAX_ROUNDS = 1000
"""The rounds a pump of the pins runs before it raises a queue that did not drain: `FprimePins.cpp`'s `MAX_ROUNDS`,
written here on purpose, so a change to the pins' bound fails the drain-limit tests until they are changed with it."""


def _health(writes: list[tuple[str, int, Any]], rate_groups: list[str]) -> list[tuple[str, int, Any]]:
    """The rate groups' writes among drained ones.

    Args:
        writes: drained writes, as `decoded` gives them.
        rate_groups: the rate groups.

    Returns:
        Those of the rate groups' channels, in order.
    """
    return [write for write in writes if write[0].startswith(tuple(f"{g}." for g in rate_groups))]


def _telemetry_packets(station: FprimeStation, downlink: tuple[bytes, bytes]) -> int:
    """How many of a drain's packets are telemetry, by their descriptors.

    Args:
        station: the station on the copy.
        downlink: the packets back to back, and each packet's size as native U32, as `telemetry` gives them.

    Returns:
        The packets whose descriptor is `FW_PACKET_TELEM`.
    """
    data, sizes = downlink
    apids = station.dictionary.type("ComCfg.Apid").constants
    assert apids is not None, "`ComCfg.Apid` is an enum"
    width = station.dictionary.type("FwPacketDescriptorType").dtype.itemsize
    starts = np.cumsum([0, *np.frombuffer(sizes, np.uint32).tolist()])[:-1]
    descriptors = [int.from_bytes(data[start : start + width], "big") for start in starts]
    return descriptors.count(apids["FW_PACKET_TELEM"])


def test_each_frame_s_rate_group_writes_are_downlinked_within_its_step(
    booted: ModuleType,
    station: FprimeStation,
    rate_groups: list[str],
    decoded: Callable[[Any], list[tuple[str, int, Any]]],
    configuration: str,
    bus: list[tuple[int, bytes]],
    wire: Callable[..., Callable[..., int]],
) -> None:
    """After each step, its frame's rate group writes are down, each tagged with that frame's time.

    The first frame is at 1.500007 s, so its writes are tagged with that time in ns, microseconds
    included. Nothing of a frame is left to come down after the step that ran it.

    Args:
        booted: the test's copy of the deployment, booted idle on the case's parameters.
        station: the station on it.
        rate_groups: the copy's rate groups.
        decoded: drains the station's telemetry as values.
        configuration: the copy's configuration.
        bus: every role's bus message on its LabBusDriver port.
        wire: wires the copy to the bus.
    """
    step = wire(booted, configuration, bus)

    step(FIRST)
    writes = _health(decoded(station), rate_groups)
    assert writes
    assert {t for _, t, _ in writes} == {FIRST}

    step(2 * NS)
    writes = _health(decoded(station), rate_groups)
    assert writes
    assert {t for _, t, _ in writes} == {2 * NS}
    assert _health(decoded(station), rate_groups) == []


def test_each_rate_group_runs_once_every_divider_ticks(
    booted: ModuleType,
    station: FprimeStation,
    configuration: str,
    tmp_path: Path,
    bus: list[tuple[int, bytes]],
    wire: Callable[..., Callable[..., int]],
) -> None:
    """Each rate group's `CycleCount` advances by one once every divider ticks, its own divider.

    A rate group `<stem>RateGroup` runs at the constant `<stem>Divider` of the configuration's
    GNC sub-topology. The count is taken over ten of the dividers' least common multiple, a whole
    number of every divider, which holds whatever tick the driver starts on.

    Args:
        booted: the test's copy of the deployment, booted idle on the case's parameters.
        station: the station on it.
        configuration: the copy's configuration.
        tmp_path: where the configuration's topology is rendered.
        bus: every role's bus message on its LabBusDriver port.
        wire: wires the copy to the bus.
    """
    constants = read(fpp_files(configuration, tmp_path)).constants
    dividers = {
        name.removeprefix(f"{configuration}.").removesuffix("Divider") + "RateGroup": int(divider)
        for name, divider in constants.items()
        if name.startswith(f"{configuration}.") and name.endswith("Divider")
    }
    assert dividers
    ticks = 10 * math.lcm(*dividers.values())
    station.telemetry()

    step = wire(booted, configuration, bus)
    for tick in range(1, ticks + 1):
        step(tick * NS)

    downlinked = station.decode([station.telemetry()])
    for group, divider in dividers.items():
        name = f"{group}.CycleCount"
        _, counts = downlinked[name]
        assert len(counts) == ticks // divider, group
        assert np.diff(counts).tolist() == [1] * (len(counts) - 1), group


def _dispatcher_depth(configuration: str) -> int:
    """The depth of the command dispatcher's queue, `CdhCoreConfig.QueueSizes.cmdDisp`.

    Args:
        configuration: the configuration.

    Returns:
        The depth, in messages.
    """
    return int(configuration_model(configuration).constants["CdhCoreConfig.QueueSizes.cmdDisp"])


def test_the_most_commands_the_limits_allow_between_two_steps_are_each_answered_by_the_next_step(
    wired_copy: WiredCopy,
) -> None:
    """One fewer command than the dispatcher's queue depth, sent between two steps, is each answered `OK` by the step.

    That is `fsw/README.md`'s operating limit: fewer commands to one copy between two of its steps than
    `CdhCoreConfig::QueueSizes::cmdDisp`.

    Args:
        wired_copy: the test's booted copy wired to the bus, with its station.
    """
    contexts = range(1, _dispatcher_depth(wired_copy.configuration))
    for context in contexts:
        wired_copy.station.uplink("cmdDisp.CMD_NO_OP", {}, context)

    wired_copy.step(FIRST)

    responses = wired_copy.station.responses()
    expected = [(context, "OK", None) for context in contexts]
    assert responses == expected, f"{len(contexts)} commands drew {responses}, not {len(contexts)} OKs"


def test_as_many_commands_as_the_dispatcher_s_queue_depth_end_the_run_naming_the_full_queue(
    wired_copy: WiredCopy,
) -> None:
    """Commands to the dispatcher's queue depth, sent between two steps, fill it, and the step raises, naming the queue.

    Past `fsw/README.md`'s operating limits, the pins end the run before one more command would be dropped by F´.

    Args:
        wired_copy: the test's booted copy wired to the bus, with its station.
    """
    depth = _dispatcher_depth(wired_copy.configuration)
    for context in range(1, depth + 1):
        wired_copy.station.uplink("cmdDisp.CMD_NO_OP", {}, context)

    with pytest.raises(RuntimeError, match=rf"queue \S*cmdDisp reached its depth {depth}: "):
        wired_copy.step(FIRST)


class TestTheDrainLimitOnMockReposting:
    """A step's pump runs at most `MAX_ROUNDS` rounds, then raises the queue that did not drain, naming it.

    `MockReposting`'s reposter mock, commanded a chain length, starts a chain of that many messages on its own queue
    on each even tick, one dispatched per round. A chain of `MAX_ROUNDS` empties the queue in the last round; one
    longer leaves its last message.
    """

    @pytest.fixture(autouse=True)
    def _booted(self, mock_adapter: Callable[[str], AdapterAndStation]) -> None:
        """Holds the booted `MockReposting` and its station.

        Args:
            mock_adapter: boots a test mock configuration's adapter.
        """
        self.adapter, self.station = mock_adapter("MockReposting")

    def arm(self, length: int) -> None:
        """Commands each later chain's length, and steps the tick that answers it, which runs no chain.

        Args:
            length: the messages in a chain.
        """
        self.station.uplink(
            "reposter.chain", self.station.dictionary.arguments("reposter.chain", {"length": length}), 1
        )
        self.adapter.tick(NS, {})
        assert self.station.responses() == [(1, "OK", None)], "the chain command is answered OK by its step"

    def test_a_chain_of_max_rounds_messages_drains_within_the_step(self) -> None:
        """A chain of `MAX_ROUNDS` messages drains in the step's last round, and the step returns.

        A raise fails the test with the pins' own message, so the step's return is the assertion.
        """
        self.arm(MAX_ROUNDS)

        self.adapter.tick(2 * NS, {})

    def test_a_chain_one_longer_ends_the_step_naming_the_queue_that_did_not_drain(self) -> None:
        """A chain of `MAX_ROUNDS` + 1 leaves a message after the last round, and the step raises, naming the queue."""
        self.arm(MAX_ROUNDS + 1)

        with pytest.raises(
            RuntimeError, match=rf"queue \S*reposter did not drain: messages left 1, rounds {MAX_ROUNDS}$"
        ):
            self.adapter.tick(2 * NS, {})


class TestOneStepOnMockActuation:
    """One step of `MockActuation`, whose actuator mock writes a channel nearly a packet wide."""

    @pytest.fixture(autouse=True)
    def _booted(self, mock_actuation_adapter: AdapterAndStation) -> None:
        """Holds the booted `MockActuation` and its station.

        Args:
            mock_actuation_adapter: the adapter and the station on it.
        """
        self.adapter, self.station = mock_actuation_adapter

    def test_a_frame_of_several_packets_comes_down_whole(self) -> None:
        """One mark's frame spans several packets, and its write comes down once, at the step's time."""
        self.station.uplink("actuator.mark", {}, 1)

        self.adapter.tick(NS, {})
        downlink = self.station.telemetry()
        wide = self.station.decode([downlink], ["actuator.wide"])["actuator.wide"]

        assert _telemetry_packets(self.station, downlink) >= 2, "the frame fills several telemetry packets"
        assert wide.values.tolist() == [np.asarray(Actuator(None).mark().wide).tolist()], (
            "the mark's wide value comes down once"
        )
        assert wide.times.tolist() == [NS], "it carries the step's time"

    @pytest.mark.parametrize("value", [-(2**15), 2**15 - 1], ids=["least", "greatest"])
    def test_the_f_prime_build_reads_an_i16_argument_at_its_least_and_greatest_as_sent(self, value: int) -> None:
        """The mock actuator's echo writes the I16 it was sent, unchanged, in the frame that ran it.

        Args:
            value: the I16 sent.
        """
        args = self.station.dictionary.arguments("actuator.echo", {"value": value})
        self.station.uplink("actuator.echo", args, 1)

        self.adapter.tick(NS, {})
        echoed = self.station.decode([self.station.telemetry()], ["actuator.echoed"])["actuator.echoed"]

        assert echoed.values.tolist() == [value], "the channel holds the value as sent"
        assert echoed.times.tolist() == [NS], "it carries the step's time"
