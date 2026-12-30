"""The lab adapter: each configuration's F´ build as a WiseDynamics FSW build, on its bus bytes.

Each configuration's sensor bytes go in; the test mock `MockActuation`'s actuator bytes come back
as commands. Skipped without every deployment `just fsw` builds.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from Basilisk.architecture.messaging.SCStatesMsgPayload import SCStatesMsgPayload

import lab.adapter as adapter_module
from conftest import AdapterAndStation, MockActuationCase
from fsw.codegen.deployment import (
    bus_port,
    configuration_model,
    tick_period,
)
from fsw.codegen.roles import taken
from fsw.mock import MOCK
from fsw.payloads import Payload, payload_type
from ground.fprime_station import FprimeStation
from lab import Adapter, built
from lab.bus_emulator import serialize
from lab.power_cycle import power_cycle

if TYPE_CHECKING:
    from lab.fsw_extension import FswExtension

NS = 1_000_000_000
"""ns per s."""


@pytest.fixture
def adapter(fprime_configuration: str, prm_record: Path) -> Adapter:
    """The configuration's adapter on the case's record, booted.

    Args:
        fprime_configuration: the configuration.
        prm_record: the case's parameter record.

    Returns:
        The adapter.
    """
    if not built(fprime_configuration):
        pytest.skip(f"the F´ build of {fprime_configuration} is absent; run `just fsw`")
    adapter = Adapter(fprime_configuration, prm_record)
    adapter.boot()
    return adapter


def _clone(payload: Payload) -> Payload:
    """A fresh payload of the same class holding the same values.

    Args:
        payload: a Basilisk payload.

    Returns:
        The clone.
    """
    clone = type(payload)()
    for field in type(payload).__dtype__.names:
        setattr(clone, field, getattr(payload, field))
    return clone


def _assert_commands_of_its_actuators(configuration: str, commands: Mapping[str, Any]) -> None:
    """A tick's commands are of the configuration's actuator roles, each its payload class.

    Args:
        configuration: the configuration.
        commands: what a tick returned, by role.
    """
    actuators = {
        role.role: role for role in taken(configuration_model(configuration), configuration) if not role.sensor
    }
    assert set(commands) <= set(actuators), sorted(commands)
    for role, payload in commands.items():
        assert type(payload) is payload_type(actuators[role].bus), role


def test_the_adapter_ticks_at_its_configuration_s_base_tick_and_commands_only_its_actuators(
    configuration: str, messages_by_role: dict[str, Any], adapter: Adapter
) -> None:
    """Booted, each tick returns commands of the configuration's actuator roles alone, if any.

    A configuration taking no actuator role commands nothing.

    Args:
        configuration: the configuration.
        messages_by_role: a message for each sensor role the configuration takes.
        adapter: the configuration's adapter, booted.
    """
    assert adapter.period_s == tick_period(configuration)
    for k in (1, 2):
        _assert_commands_of_its_actuators(configuration, adapter.tick(k * NS, messages_by_role))


def test_each_tick_writes_each_role_s_message_as_it_stands_into_its_receive_buffer(
    adapter: Adapter,
    configuration: str,
    messages_by_role: dict[str, Any],
    bus_by_role: dict[str, tuple[int, bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """At each tick's step, the receive buffers hold that tick's messages, as the emulator writes them.

    The buffers are read when the copy steps, so a copy made after the step shows. The same
    mapping's payloads changed in place reach the next tick, as `FswHost`'s live views do, and a
    tick given another mapping writes that one's.

    Args:
        adapter: the configuration's adapter, booted.
        configuration: the configuration.
        messages_by_role: a message for each sensor role the configuration takes.
        bus_by_role: each sensor role's LabBusDriver port and message bytes.
        monkeypatch: records the next boot's copy's receive buffers as each step finds them.
    """
    if not bus_by_role:
        pytest.skip(f"{configuration} takes no sensor role")
    buffers: dict[int, memoryview] = {}
    stepped: list[dict[int, bytes]] = []
    cycle = adapter_module.power_cycle

    def recorded(configuration: str) -> FswExtension:
        """A fresh copy whose receive buffers are recorded by port, and read at each step.

        Args:
            configuration: the configuration.

        Returns:
            The copy.
        """
        fsw = cycle(configuration)
        make = fsw.receive_buffer

        def receive_buffer(port: int, size: int) -> memoryview:
            """Makes the port's buffer and records it.

            Args:
                port: the port.
                size: its bytes.

            Returns:
                The buffer.
            """
            buffers[port] = make(port, size)
            return buffers[port]

        step = fsw.step

        def read_then_step(t_ns: int) -> int:
            """Records the receive buffers as the step finds them, then steps.

            Args:
                t_ns: ns, the step's time.

            Returns:
                What the step returns.
            """
            stepped.append({port: bytes(buffer) for port, buffer in buffers.items()})
            return step(t_ns)

        monkeypatch.setattr(fsw, "receive_buffer", receive_buffer)
        monkeypatch.setattr(fsw, "step", read_then_step)
        return fsw

    monkeypatch.setattr(adapter_module, "power_cycle", recorded)
    adapter.boot()
    first = dict(bus_by_role.values())
    others = {role: _clone(payload) for role, payload in messages_by_role.items()}

    adapter.tick(NS, messages_by_role)
    assert stepped[-1] == first

    for payload in messages_by_role.values():
        for field in type(payload).__dtype__.names:
            setattr(payload, field, [value + 1.0 for value in getattr(payload, field)])
    adapter.tick(2 * NS, messages_by_role)
    moved = {port: serialize(messages_by_role[role]) for role, (port, _) in bus_by_role.items()}
    assert moved != first
    assert stepped[-1] == moved

    adapter.tick(3 * NS, others)
    assert stepped[-1] == first


def test_a_role_s_message_of_another_class_is_refused_naming_both(
    configuration: str, messages_by_role: dict[str, Any], adapter: Adapter
) -> None:
    """A tick whose role's message is not the class its bus struct mirrors names both classes.

    Args:
        configuration: the configuration.
        messages_by_role: a message for each sensor role the configuration takes.
        adapter: the configuration's adapter, booted.
    """
    if not messages_by_role:
        pytest.skip(f"{configuration} takes no sensor role")
    role = sorted(messages_by_role)[0]
    wanted = type(messages_by_role[role]).__name__

    with pytest.raises(
        TypeError, match=f"role {role}'s message is a SCStatesMsgPayload, but its bus struct mirrors {wanted}"
    ):
        adapter.tick(NS, {**messages_by_role, role: SCStatesMsgPayload()})


def test_each_boot_power_cycles_a_fresh_copy(
    configuration: str, messages_by_role: dict[str, Any], adapter: Adapter
) -> None:
    """A second boot powers on another copy, where one copy refuses a second boot.

    Args:
        configuration: the configuration.
        messages_by_role: a message for each sensor role the configuration takes.
        adapter: the configuration's adapter, booted.
    """
    adapter.tick(NS, messages_by_role)

    adapter.boot()

    _assert_commands_of_its_actuators(configuration, adapter.tick(NS, messages_by_role))


def test_a_tick_missing_a_role_the_cdh_converts_is_refused_naming_it(
    configuration: str, messages_by_role: dict[str, Any], adapter: Adapter
) -> None:
    """A tick without a converted role's message names the role and the messages it was given.

    Args:
        configuration: the configuration.
        messages_by_role: a message for each sensor role the configuration takes.
        adapter: the configuration's adapter, booted.
    """
    if not messages_by_role:
        pytest.skip(f"{configuration} takes no sensor role")
    role = sorted(messages_by_role)[0]
    messages = {other: m for other, m in messages_by_role.items() if other != role}

    given = sorted(messages)
    lacking = re.escape(f"takes the role {role}, which the vehicle's messages {given} lack")
    with pytest.raises(KeyError, match=lacking):
        adapter.tick(NS, messages)


def test_a_tick_that_is_not_a_whole_microsecond_is_refused_naming_its_time(
    messages_by_role: dict[str, Any], adapter: Adapter
) -> None:
    """A tick at a whole microsecond steps; one 500 ns past it raises, naming its time.

    Args:
        messages_by_role: a message for each sensor role the configuration takes.
        adapter: the configuration's adapter, booted.
    """
    whole = NS + 1_000
    adapter.tick(whole, messages_by_role)

    with pytest.raises(RuntimeError, match=f"tick at {whole + 500} ns "):
        adapter.tick(whole + 500, messages_by_role)


def test_the_build_names_the_pinned_framework_tag_and_the_project_version(adapter: Adapter, pinned_tag: str) -> None:
    """`build` is the adapter, the F´ tag the justfile pins and the dictionary's project version.

    Args:
        adapter: the configuration's adapter, booted.
        pinned_tag: the F´ tag the justfile pins.
    """
    build = adapter.build

    assert build["host"] == "lab.Adapter", "the build names its host"
    assert build["frameworkVersion"] == pinned_tag, "the build names the pinned framework tag"
    assert build["projectVersion"], "the build names the project version"


class TestTheAdapterWithAStation:
    """The adapter flown through a ground station on its dictionary."""

    @pytest.fixture(autouse=True)
    def _station(self, adapter: Adapter, messages_by_role: dict[str, Any]) -> None:
        """Holds the adapter, the vehicle's messages and a station on the adapter.

        Args:
            adapter: the configuration's adapter, booted.
            messages_by_role: a message for each sensor role the configuration takes.
        """
        self.adapter = adapter
        self.messages = messages_by_role
        self.station = FprimeStation(adapter, adapter.dictionary)

    def test_a_command_goes_up_to_the_current_copy_and_its_response_comes_back(self) -> None:
        """Through the station on the adapter, a command runs at the next tick, answered by context."""
        self.station.uplink("prmDb.PRM_SAVE_FILE", {}, 4)
        assert self.station.responses() == [], "no response comes before the tick"
        self.adapter.tick(NS, self.messages)

        assert self.station.responses() == [(4, "OK", None)], "the command is answered OK by its context"
        assert self.station.period_s == self.adapter.period_s, "the station holds the adapter's period"

    def test_the_first_frame_downlinks_boot_s_framework_version(self, pinned_tag: str) -> None:
        """After one tick, the first frame carries the framework version F´ wrote at boot, tagged 0.

        Args:
            pinned_tag: the F´ tag the justfile pins.
        """
        self.adapter.tick(NS, self.messages)

        version = self.station.decode([self.station.telemetry()], ["version.FrameworkVersion"])
        times, values = version["version.FrameworkVersion"]

        assert times.tolist() == [0], "the version is tagged with boot's time"
        assert values.tolist() == [pinned_tag], "the version is the pinned F´ tag"

    def test_the_telemetry_is_the_downlink_of_the_ticks_drained_since_the_last_call(
        self, rate_groups: list[str]
    ) -> None:
        """Two ticks' downlink comes down together, each GNC value tagged with its tick, then none.

        The channels read are the rate groups' cycle counts, which the GNC writes every tick, and the
        framework version, which F´ wrote at boot and the first frame already carried.

        Args:
            rate_groups: the configuration's rate groups.
        """
        self.adapter.tick(NS, self.messages)
        self.station.telemetry()
        self.adapter.tick(2 * NS, self.messages)
        self.adapter.tick(3 * NS, self.messages)
        names = [f"{group}.CycleCount" for group in rate_groups]
        assert names, "the configuration has rate groups"

        decoded = self.station.decode([self.station.telemetry()], [*names, "version.FrameworkVersion"])
        drained = self.station.decode([self.station.telemetry()])

        assert "version.FrameworkVersion" not in decoded, "a channel not written since the previous frame is not sent"
        assert {name: writes.times.tolist() for name, writes in decoded.items() if name in names} == {
            name: [2 * NS, 3 * NS] for name in names
        }, "each cycle count comes down once per drained tick, tagged with its tick"
        assert drained == {}, "a drain empties the downlink"

    def test_a_boot_drops_the_downlink_an_earlier_copy_left_undrained(self) -> None:
        """A power cycle keeps no frame of the copy before it.

        The first tick's frames are drained, which shows a tick downlinks; the second tick's are left
        in the copy that the boot replaces.
        """
        self.adapter.tick(NS, self.messages)
        first = self.station.decode([self.station.telemetry()])
        self.adapter.tick(2 * NS, self.messages)

        self.adapter.boot()
        after = self.station.decode([self.station.telemetry()])

        assert first, "a tick downlinks"
        assert after == {}, "the boot keeps no frame of the copy before it"


def test_each_tick_returns_each_actuator_command_its_gnc_sent_as_its_message(
    mock_actuation: MockActuationCase,
    mock_actuation_adapter: AdapterAndStation,
    holds: Callable[[Any, Mapping[str, Any]], None],
) -> None:
    """MockActuation's adapter returns, each tick, the role's payload the Python build makes.

    The test mock sends its command every other tick; the adapter reads the bytes back into the
    role's `messaging.<Name>Payload`, field for field the Python build's, returns the same commands
    each tick it sends, and none at a tick it does not.

    Args:
        mock_actuation: the configuration, its role, the Python build's command and the record.
        mock_actuation_adapter: the booted adapter, and a station on it.
        holds: asserts a payload holds values.
    """
    adapter = mock_actuation_adapter.adapter
    role, python = mock_actuation.role, mock_actuation.command

    ticks = []
    for k in (1, 3):
        tick = adapter.tick(k * NS, {})
        assert list(tick) == [role.role]
        assert type(tick[role.role]) is type(python)
        holds(tick[role.role], {f: getattr(python, f) for f in type(python).__dtype__.names})
        ticks.append(tick)
        assert adapter.tick((k + 1) * NS, {}) == {}
    assert ticks[1] is ticks[0]


class _StepReportingAnotherPort:
    """A booted copy whose step reports another port's bit on a step that wrote nothing.

    The real step cannot report that bit, because that port has no transmit buffer. A vehicle with a second
    actuator role would report a mask without the role's bit, and the adapter treats the two alike. Every other
    call reaches the copy that `lab.power_cycle.power_cycle` gives.

    Attributes:
        reported: what each step reported, in order.
    """

    reported: list[int]

    def __init__(self, bit: int) -> None:
        """Reports `bit` on each step that wrote nothing.

        Args:
            bit: the other port's bit.
        """
        self._bit = bit
        self.reported = []

    def power_cycle(self, configuration: str) -> _StepReportingAnotherPort:
        """Powers on a fresh copy, as `lab.power_cycle.power_cycle` does, and steps it through this mock.

        Args:
            configuration: the configuration.

        Returns:
            This mock, on the copy.
        """
        self._fsw = power_cycle(configuration)
        return self

    def __getattr__(self, name: str) -> object:
        """The copy's own attribute, for every call but `step`.

        Args:
            name: the attribute.

        Returns:
            The copy's attribute.
        """
        return getattr(self._fsw, name)

    def step(self, t_ns: int) -> int:
        """Steps the copy, and reports the mask it wrote, or the other port's bit when it wrote none.

        Args:
            t_ns: ns, the step's time.

        Returns:
            What the adapter is told the step wrote.
        """
        self.reported.append(self._fsw.step(t_ns) or self._bit)
        return self.reported[-1]


def test_a_tick_whose_step_wrote_only_another_port_neither_returns_nor_reads_the_role_s_command(
    mock_actuation: MockActuationCase,
    mock_actuation_adapter: AdapterAndStation,
    holds: Callable[[Any, Mapping[str, Any]], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A step that reports only the bit of the port after the wheel's returns no command and copies nothing.

    The step is mocked to report that bit when it wrote nothing (see `_StepReportingAnotherPort`). The real
    step wrote the wheel at tick 1, and the test then changes the payload, so a copy at tick 2 would show.

    Args:
        mock_actuation: the configuration, its role, the Python build's command and the record.
        mock_actuation_adapter: the booted adapter, and a station on it.
        holds: asserts a payload holds values.
        monkeypatch: points the adapter's next boot at the mock.
    """
    adapter = mock_actuation_adapter.adapter
    role = mock_actuation.role
    port = bus_port(mock_actuation.configuration, role.output, contract=MOCK)
    copy = _StepReportingAnotherPort(1 << (port + 1))
    monkeypatch.setattr(adapter_module, "power_cycle", copy.power_cycle)
    adapter.boot()
    payload = adapter.tick(NS, {})[role.role]
    assert copy.reported == [1 << port], (
        f"the boot's copy reported {copy.reported}, not the wheel's bit {1 << port:#x} once: its step is not the mock"
    )
    standing = {field: [value + 1.0 for value in getattr(payload, field)] for field in type(payload).__dtype__.names}
    for field, value in standing.items():
        setattr(payload, field, value)

    commands = adapter.tick(2 * NS, {})

    assert commands == {}, f"a step that wrote only port {port + 1} returned commands for {sorted(commands)}"
    holds(payload, standing)
