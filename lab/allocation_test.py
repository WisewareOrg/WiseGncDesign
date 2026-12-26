"""The flight software allocates nothing once its first step has run.

The development plan holds F´'s rule CPP-1 with this test: each configuration steps with a command
uplinked and its responses and telemetry drained, and nothing the flight software runs in those
steps may allocate. An algorithm's own test holds the steps only its commands reach. Skipped
without the deployment `just fsw` builds.
"""

from collections.abc import Callable
from types import ModuleType

import pytest

from conftest import Allocations, flight_frames
from ground.fprime_station import FprimeStation

NS = 1_000_000_000
"""ns per s."""

STEPS = 20
"""The steps traced after the first."""


FLIGHT = "Gnc::Algorithm::step(double)"
"""A frame of this repository's flight code, as the trace names it."""

FRAMES = [
    pytest.param(
        ["operator new", "std::vector<int>::push_back", FLIGHT, "Pins::step"],
        [FLIGHT, "Pins::step"],
        id="flight_code_under_the_library",
    ),
    pytest.param(
        ["Fw::MallocAllocator::allocate", "Os::Generic::PriorityQueue::create"],
        ["Fw::MallocAllocator::allocate", "Os::Generic::PriorityQueue::create"],
        id="f_prime_code",
    ),
    pytest.param(["Pins::step", FLIGHT], [], id="the_pins_own_allocation_is_test_equipment"),
    pytest.param(["pybind11::cpp_function::initialize", FLIGHT], [], id="pybind11_own_allocation_is_test_equipment"),
    pytest.param(
        [FLIGHT, "Pins::step", "pybind11::cpp_function::dispatcher"],
        [FLIGHT, "Pins::step", "pybind11::cpp_function::dispatcher"],
        id="flight_code_called_by_the_pins",
    ),
    pytest.param(["PyObject_Malloc", "_PyEval_EvalFrameDefault"], [], id="python_only"),
    pytest.param(["operator new", "std::allocator<int>::allocate"], [], id="library_only"),
    pytest.param([], [], id="no_frames"),
]


@pytest.mark.parametrize(("frames", "reported"), FRAMES)
def test_an_allocation_is_the_flight_software_s_when_its_innermost_code_is_not_test_equipment(
    frames: list[str], reported: list[str]
) -> None:
    """The trace's classifier reports this repository's and F´'s frames, and drops the test equipment's.

    The permanent proof that the checks below can fail on a flight allocation: a `new` in this
    repository's code survives the classifier, and one the pins or Python make does not.

    Args:
        frames: an allocation's native stack, innermost first.
        reported: the frames reported, none when the allocation is not the flight software's.
    """
    found = flight_frames(frames)

    assert found == reported, f"{frames} reported as {found}, expected {reported}"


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


def test_the_trace_sees_boot_s_allocations_by_malloc_and_by_new(
    fsw: ModuleType,
    prm: str,
    parameter_ids: list[int],
    flight_allocations: Callable[[Callable[[], object]], Allocations],
) -> None:
    """Boot allocates F´'s queues through `malloc`, and the pins' and pybind11's strings and vectors through `new`.

    The control on the test above: there, no allocation means a step allocated nothing, not that
    the trace read no native frame or saw no `new`. Boot makes no allocation under this repository's
    own frames, so the table above holds that class. Skipped where the trace cannot see a `new`, as
    the fixture says.

    Args:
        fsw: the test's copy of the deployment, not yet booted.
        prm: the case's parameter file.
        parameter_ids: every parameter's ID, which boot holds valid.
        flight_allocations: the flight software's allocations while a function runs.
    """
    allocations = flight_allocations(lambda: fsw.boot(prm, parameter_ids))

    assert any(" by Fw::" in a or " by Os::" in a for a in allocations.flight), (
        f"boot's {len(allocations.flight)} flight allocations name no F´ frame, so the trace reads no native frame:"
        f" {allocations.flight}"
    )
    assert allocations.by_operator_new > 0, (
        "boot's trace holds no allocation by operator new, though the pins and pybind11 build strings and vectors"
        " there, so the trace cannot see a new"
    )
