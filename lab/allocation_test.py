"""The flight software allocates nothing once its first step has run.

ADR 0007 rev 1 holds F´'s rule CPP-1 with this test: each configuration steps with a command
uplinked and its responses and telemetry drained, and nothing the flight software runs in those
steps may allocate. An algorithm's own test holds the steps only its commands reach. Skipped
without the deployment `just fsw` builds.
"""

from collections.abc import Callable
from types import ModuleType

from ground.fprime_station import FprimeStation

NS = 1_000_000_000
"""ns per s."""

STEPS = 20
"""The steps traced after the first."""


def test_no_step_after_the_first_allocates(
    booted: ModuleType,
    station: FprimeStation,
    configuration: str,
    bus: list[tuple[int, bytes]],
    wire: Callable[..., Callable[..., int]],
    flight_allocations: Callable[[Callable[[], object]], list[str]],
):
    """Each step after the first, with a command up and its response and telemetry down, allocates nothing.

    Args:
        booted: the test's copy of the deployment, booted idle on the case's parameters.
        station: the station on it.
        configuration: the copy's configuration.
        bus: every role's bus message on its LabBusDriver port.
        wire: wires the copy to the bus.
        flight_allocations: the flight software's allocations while a function runs.
    """
    step = wire(booted, configuration, bus)
    step(NS)
    responses: list[str] = []

    def steps() -> None:
        """Uplinks a command each step, then steps and drains the ground's side."""
        for tick in range(2, STEPS + 2):
            station.uplink("cmdDisp.CMD_NO_OP", {}, tick)
            step(tick * NS)
            responses.extend(response for _, response, _ in station.responses())
            station.telemetry()

    assert flight_allocations(steps) == []
    assert responses == ["OK"] * STEPS, "every step's command ran"
