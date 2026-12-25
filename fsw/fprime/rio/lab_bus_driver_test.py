"""LabBusDriver moves bus bytes through fixed buffers made at boot; an undeliverable push ends the flight.

On a booted copy of the deployment, for every sensor role a configuration takes: a receive buffer
one byte short of the role's message, and one over, each trip F´'s own assert at the step, which
takes F´'s fatal route and ends the flight, and a buffer is made only before the first step, once
per port. Back the other way, each step returns which transmit buffers its GNC wrote, holding the
bytes it sent, flown on the test mock `MockActuation`; bytes of another size than a port's
transmit buffer, or for a port with none, trip F´'s assert. Skipped without the deployment
`just fsw` builds, as the `boot` and `bus_by_role` fixtures skip.
"""

import os
import re
import resource
import signal
import warnings
from collections.abc import Callable
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple

import pytest

from fsw.codegen.deployment import bus_port, configuration_model
from fsw.codegen.roles import Role, taken
from fsw.mock import MOCK
from lab.bus_emulator import serialize

NS = 1_000_000_000
"""ns per s."""

_DRIVER = r'^Assert: "[^"]*fsw/fprime/rio/LabBusDriver\.cpp:\d+"'
"""An assert LabBusDriver's own checks raise."""

_TOPOLOGY = r'^Assert: "[^"]*FswTopologyAc\.cpp:\d+"'
"""An assert the deployment's generated port calls raise: bytes too short."""


DEADLINE_S = 10
"""s a flight run by `_ended_by` has to end before it is stopped."""


class Ended(NamedTuple):
    """How a flight ended.

    Attributes:
        signal: the signal that ended the flight's process, `None` when it returned or raised.
        output: what the process wrote to its standard output and error.
    """

    signal: int | None
    output: str


def _ended_by(run: Callable[[], object]) -> Ended:
    """Runs a flight in a forked child, which ends the child, and reports how it ended.

    The child only steps a copy booted in the parent and exits; it never returns into pytest. A
    flight that does not end by the deadline is ended by `SIGALRM`, which is not `SIGABRT`.

    Args:
        run: steps the flight.

    Returns:
        The signal that ended the child, and what it wrote.
    """
    read, write = os.pipe()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        pid = os.fork()
    if pid == 0:
        try:
            os.close(read)
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            signal.alarm(DEADLINE_S)
            os.dup2(write, 1)
            os.dup2(write, 2)
            run()
        finally:
            os._exit(0)
    os.close(write)
    with os.fdopen(read, "rb") as pipe:
        output = pipe.read().decode(errors="replace")
    _, status = os.waitpid(pid, 0)
    return Ended(os.WTERMSIG(status) if os.WIFSIGNALED(status) else None, output)


def _assert_ended_with_fatal(ended: Ended, source: str) -> None:
    """The flight ended by `SIGABRT`, after F´'s fatal text of the assert expected.

    Args:
        ended: how the flight ended.
        source: the assert expected, by its file.
    """
    assert ended.signal == signal.SIGABRT, f"ended by signal {ended.signal}; wrote {ended.output!r}"
    assert re.search(source, ended.output, re.MULTILINE), f"F´'s fatal text lacks {source}: {ended.output!r}"


@pytest.mark.parametrize(
    ("change", "source"),
    [(lambda data: data[:-1], _TOPOLOGY), (lambda data: data + bytes(1), _DRIVER)],
    ids=["one-short", "one-over"],
)
def test_a_receive_buffer_lab_bus_driver_cannot_deliver_ends_its_flight_with_f_prime_s_fatal(
    configuration: str,
    boot: Callable[..., tuple[ModuleType, Any]],
    wire: Callable[..., Any],
    bus_by_role: dict[str, tuple[int, bytes]],
    change: Callable[[bytes], bytes],
    source: str,
) -> None:
    """Each role's buffer of another size than its message trips F´'s assert, which ends the flight.

    One short of the role's message fails the connected port's deserialization, and one over
    fails LabBusDriver's check that the port consumed every byte. The flight ends, so each size
    flies a copy of its own; a copy whose buffer fits steps first, so the fatal text comes from
    the size under test.

    Args:
        configuration: the configuration.
        boot: boots the configuration.
        wire: steps a copy on a bus.
        bus_by_role: each role's LabBusDriver port and message bytes.
        change: the buffer's bytes, from the message's.
        source: the assert expected, by its file.
    """
    if not bus_by_role:
        pytest.skip(f"{configuration} takes no sensor role")
    for port, data in bus_by_role.values():
        fits, _ = boot(configuration)
        wire(fits, configuration, [(port, data)])(NS)
        fsw, _ = boot(configuration)
        step = wire(fsw, configuration, [(port, change(data))])

        _assert_ended_with_fatal(_ended_by(partial(step, NS)), source)


def test_a_buffer_is_made_once_per_port_and_only_before_the_first_step(
    booted: ModuleType,
    fprime_configuration: str,
    boot: Callable[..., tuple[ModuleType, Any]],
    wire: Callable[..., Any],
) -> None:
    """A second buffer on a port, a port past the driver's, or a buffer after a step raise.

    The buffers made here fit no port's struct, so the step that follows them is another copy's,
    whose actuator roles' transmit buffers fit.

    Args:
        booted: the test's copy of the deployment, booted idle on the case's parameters.
        fprime_configuration: the configuration.
        boot: boots the configuration.
        wire: steps a copy on a bus.
    """
    booted.receive_buffer(0, 8)
    booted.transmit_buffer(0, 8)
    with pytest.raises(RuntimeError, match="port 0 already has a receive buffer"):
        booted.receive_buffer(0, 8)
    with pytest.raises(RuntimeError, match="port 0 already has a transmit buffer"):
        booted.transmit_buffer(0, 8)
    with pytest.raises(IndexError, match="port 8 is past LabBusDriver's 8"):
        booted.receive_buffer(8, 8)
    with pytest.raises(IndexError, match="port -1 is past LabBusDriver's 8"):
        booted.transmit_buffer(-1, 8)

    stepped, _ = boot(fprime_configuration)
    wire(stepped, fprime_configuration, [])(NS)

    with pytest.raises(RuntimeError, match="after the first step"):
        stepped.receive_buffer(1, 8)
    with pytest.raises(RuntimeError, match="after the first step"):
        stepped.transmit_buffer(1, 8)


def test_a_receive_buffer_is_writable_and_a_transmit_buffer_is_not(booted: ModuleType) -> None:
    """The lab writes a receive buffer in place and only reads a transmit buffer.

    Args:
        booted: the test's copy of the deployment, booted idle on the case's parameters.
    """
    receive = booted.receive_buffer(0, 4)
    transmit = booted.transmit_buffer(0, 4)

    receive[:] = b"\x01\x02\x03\x04"

    assert bytes(receive) == b"\x01\x02\x03\x04"
    assert transmit.readonly
    assert not receive.readonly


def test_a_step_in_which_gnc_sends_no_actuator_command_writes_no_transmit_buffer(
    booted: ModuleType, fprime_configuration: str, bus: list[tuple[int, bytes]], wire: Callable[..., Any]
) -> None:
    """A configuration taking no actuator role writes no transmit buffer.

    Args:
        booted: the test's copy of the deployment, booted idle on the case's parameters.
        fprime_configuration: the configuration.
        bus: every sensor role's bus message on its LabBusDriver port.
        wire: steps a copy on a bus.
    """
    roles = taken(configuration_model(fprime_configuration), fprime_configuration)
    if any(not role.sensor for role in roles):
        pytest.skip(f"{fprime_configuration} takes an actuator role")
    step = wire(booted, fprime_configuration, bus)

    assert step(NS) == 0
    assert step(2 * NS) == 0


def test_each_step_returns_only_the_transmit_buffers_its_gnc_wrote(
    mock_actuation: tuple[str, Role, Any, Path], boot: Callable[..., tuple[ModuleType, Any]]
) -> None:
    """MockActuation's command lands in its transmit buffer, flagged by each step that sends it.

    The bytes are the bus struct F´ serializes for the command, as the Python build's CDH-out and
    RIO-out make it and the bus emulator writes it, on the port the deployment wires the role to.
    The mock sends every other step; a step that sends nothing returns no bit, and the buffer holds
    the last command.

    Args:
        mock_actuation: the configuration, its role, the Python build's command and the record.
        boot: boots the configuration.
    """
    configuration, role, command, _ = mock_actuation
    port = bus_port(configuration, role.output, contract=MOCK)
    expected = serialize(command)
    fsw, _ = boot(configuration)
    transmit = fsw.transmit_buffer(port, len(expected))

    for k, written in ((1, 1 << port), (2, 0), (3, 1 << port)):
        assert fsw.step(k * NS) == written, k
        assert bytes(transmit) == expected


@pytest.mark.parametrize("change", [-1, 1, None], ids=["one-short", "one-over", "no-buffer"])
def test_a_command_that_does_not_fit_its_transmit_buffer_ends_its_flight_with_f_prime_s_fatal(
    mock_actuation: tuple[str, Role, Any, Path], boot: Callable[..., tuple[ModuleType, Any]], change: int | None
) -> None:
    """A command of another size than its port's transmit buffer, or on a port with none, ends the flight.

    Args:
        mock_actuation: the configuration, its role, the Python build's command and the record.
        boot: boots the configuration.
        change: bytes added to the command's size, or None for no buffer on its port.
    """
    configuration, role, command, _ = mock_actuation
    port = bus_port(configuration, role.output, contract=MOCK)
    fsw, _ = boot(configuration)
    if change is not None:
        fsw.transmit_buffer(port, len(serialize(command)) + change)

    _assert_ended_with_fatal(_ended_by(partial(fsw.step, NS)), _DRIVER)


def test_seed_passes_only_under_the_sanitizer_runtime() -> None:
    """Seed, scratch only: fails wherever the AddressSanitizer runtime is not preloaded."""
    assert "libasan" in os.environ.get("LD_PRELOAD", "")
