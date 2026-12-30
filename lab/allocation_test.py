"""The flight software allocates nothing once its first step has run.

The development plan holds F´'s rule CPP-1 with this test: each configuration steps with a command
uplinked and its responses and telemetry drained, and nothing the flight software runs in those
steps may allocate. An algorithm's own test holds the steps only its commands reach. Skipped
without the deployment `just fsw` builds.
"""

from collections.abc import Callable
from types import ModuleType

import pytest

from conftest import Allocations
from ground.fprime_station import FprimeStation

NS = 1_000_000_000
"""ns per s."""

STEPS = 20
"""The steps traced after the first."""


class TestTheDeploymentAllocatesNothingAfterItsFirstStep:
    """Each configuration, stepped under memray."""

    @pytest.fixture(autouse=True)
    def _wired(
        self,
        booted: ModuleType,
        station: FprimeStation,
        configuration: str,
        bus: list[tuple[int, bytes]],
        wire: Callable[..., Callable[..., int]],
    ) -> None:
        """Wires the booted copy to the bus.

        Args:
            booted: the test's copy of the deployment, booted idle on the case's parameters.
            station: the station on it.
            configuration: the copy's configuration.
            bus: every role's bus message on its LabBusDriver port.
            wire: wires the copy to the bus.
        """
        self.station = station
        self.step = wire(booted, configuration, bus)
        self.responses: list[str] = []
        self.downlinked: list[bool] = []

    def uplink_and_step(self) -> None:
        """Uplinks a command each step, then steps and drains the ground's side, noting each drain's telemetry."""
        for tick in range(2, STEPS + 2):
            self.station.uplink("cmdDisp.CMD_NO_OP", {}, tick)
            self.step(tick * NS)
            self.responses.extend(response for _, response, _ in self.station.responses())
            self.downlinked.append(bool(self.station.decode([self.station.telemetry()])))

    def test_each_step_after_the_first_with_a_command_up_and_its_response_and_telemetry_down(
        self, flight_allocations: Callable[[Callable[[], object]], Allocations]
    ) -> None:
        """Each step after the first, with a command up and its response and telemetry down, allocates nothing.

        Args:
            flight_allocations: the flight software's allocations while a function runs.
        """
        self.step(NS)

        allocations = flight_allocations(self.uplink_and_step)

        assert allocations.flight == [], (
            f"{len(allocations.flight)} flight allocations after the first step: {allocations.flight}"
        )
        assert self.responses == ["OK"] * STEPS, "every step's command ran"
        assert self.downlinked == [True] * STEPS, "every step downlinked telemetry"
