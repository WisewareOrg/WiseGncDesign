"""Fixtures every package's tests share: an F´ copy, its station, a drain, messages, parameters.

The fixtures of a configuration's F´ build range over every configuration, one per GNC
sub-topology. A test or fixture reaching the F´ build takes `fprime_configuration`, which skips a
configuration the F´ build does not build; one needing the build, or the dictionary it generates,
skips without it. Every pytest run loads this file, the judge's included, so the FPP model is
read, and the F´ build is loaded, only by the fixtures that need them.
"""

from __future__ import annotations

import ctypes
import itertools
import json
import os
import subprocess
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple, cast

import numpy as np
import pytest

import fsw.mock
from fsw.codegen.deployment import REPOSITORY, configurations, fprime_configurations
from fsw.codegen.fpp_model import Instance
from fsw.mock import edited

if TYPE_CHECKING:
    from fsw.codegen.dictionary import Dictionary, EventRecord
    from fsw.codegen.fpp_model import Model, Struct
    from fsw.codegen.fpp_tuple import FppTuple
    from fsw.codegen.roles import Role
    from fsw.payloads import Payload
    from ground.fprime_station import FprimeStation
    from ground.radio_edge import RadioEdge
    from lab import Adapter
    from lab.fsw_extension import FswExtension


_MOCK = Path(fsw.mock.__file__).with_name("Mock.fpp")
"""The mock component's model, which includes `Extra.fppi` beside it."""

_INSTANCE = Instance("Mock.mock", "Mock.Mock", 0x1000)
"""The mock's instance."""


def pytest_configure() -> None:
    """Under `coverage run`, which sets `COVERAGE_RUN`, run the numba functions as Python, so they are measured.

    Coverage cannot trace numba's machine code; `NUMBA_DISABLE_JIT` is numba's switch for that, read when numba is
    first imported, which is after this hook. An unmeasured run compiles them.
    """
    if os.environ.get("COVERAGE_RUN"):
        os.environ["NUMBA_DISABLE_JIT"] = "1"


@pytest.fixture(scope="session", params=configurations())
def configuration(request: pytest.FixtureRequest) -> str:
    """Each configuration in turn: the name of a GNC sub-topology in `fsw/fpp/gnc/`.

    Args:
        request: carries the configuration as its parameter.

    Returns:
        The configuration.
    """
    return request.param


@pytest.fixture(scope="module")
def fprime_configuration(configuration: str) -> str:
    """The configuration, for a test reaching its F´ build; skips one the F´ build does not build.

    Args:
        configuration: the configuration.

    Returns:
        The configuration, one `fsw.codegen.deployment.fprime_configurations` selects.
    """
    if configuration not in fprime_configurations():
        pytest.skip(f"the F´ build does not build {configuration}: a member has no F´ component")
    return configuration


@pytest.fixture(scope="module")
def dictionary(fprime_configuration: str) -> Dictionary:
    """The dictionary the configuration's build generated; skips the test without it.

    Args:
        fprime_configuration: the configuration.

    Returns:
        The dictionary.
    """
    from fsw.codegen.dictionary import Dictionary

    return Dictionary(_dictionary(fprime_configuration))


@pytest.fixture(scope="module")
def dictionary_constants(dictionary: Dictionary) -> dict[str, int]:
    """The constants in the configuration's dictionary, by qualified name.

    Args:
        dictionary: the configuration's dictionary.

    Returns:
        Each constant's value, by its qualified name.
    """
    document = json.loads(dictionary.path.read_text())
    return {constant["qualifiedName"]: constant["value"] for constant in document["constants"]}


@pytest.fixture(scope="session")
def mock_dictionary() -> Dictionary:
    """The mock component's dictionary, instanced as `mock` at base ID 0x1000, from FPP alone.

    The component is `fsw/mock/Mock.fpp`, which includes `Extra.fppi` beside it.

    Returns:
        The dictionary.
    """
    from fsw.codegen.dictionary import Dictionary

    return Dictionary.from_component([_MOCK], _INSTANCE)


def render_mock_dictionary(
    directory: Path,
    *edits: tuple[str, str],
    extra: tuple[tuple[str, str], ...] = (),
    base_id: int = 0x1000,
) -> Dictionary:
    """Writes the edited mock into the directory and generates its dictionary.

    Args:
        directory: where `Mock.fpp` and `Extra.fppi` are written.
        *edits: `Mock.fpp`'s edits, each `(old, new)` as `fsw.mock.edited` applies it.
        extra: `Extra.fppi`'s edits.
        base_id: the instance's base ID.

    Returns:
        The dictionary `from_component` generates.
    """
    from fsw.codegen.dictionary import Dictionary

    (directory / "Mock.fpp").write_text(edited(_MOCK.read_text(), *edits))
    (directory / "Extra.fppi").write_text(edited(_MOCK.with_name("Extra.fppi").read_text(), *extra))
    return Dictionary.from_component([directory / "Mock.fpp"], _INSTANCE._replace(base_id=base_id))


@pytest.fixture
def fsw(fprime_configuration: str) -> FswExtension:
    """A fresh copy of the configuration's deployment, not yet booted; skips without its build.

    Args:
        fprime_configuration: the configuration.

    Returns:
        The copy.
    """
    return _copy(fprime_configuration)


@pytest.fixture
def booted(fsw: FswExtension, prm: str, parameter_ids: list[int]) -> FswExtension:
    """The test's copy of the deployment, booted idle on the case's parameters.

    Args:
        fsw: the test's copy.
        prm: the case's parameter file.
        parameter_ids: every parameter's ID, which boot holds valid.

    Returns:
        The copy, `fsw` itself.
    """
    fsw.boot(prm, parameter_ids)
    return fsw


@pytest.fixture
def station(fsw: FswExtension, dictionary: Dictionary) -> FprimeStation:
    """The ground station on the test's copy, on the dictionary the build generated.

    Args:
        fsw: the test's copy.
        dictionary: the copy's dictionary.

    Returns:
        The station.
    """
    from ground.fprime_station import FprimeStation

    return FprimeStation(fsw, dictionary)


FIRST = 1_500_007_000
"""ns, the first frame's time: the first tick the deployment steps at."""


class WiredCopy(NamedTuple):
    """A booted copy wired to the bus, with its station.

    Attributes:
        fsw: the copy, booted.
        station: the station on it.
        configuration: the copy's configuration.
        step: steps the copy at `t_ns`, writing the wired bus into its buffers first.
        events: drains the station's downlink as events, oldest first.
    """

    fsw: FswExtension
    station: FprimeStation
    configuration: str
    step: Callable[..., int]
    events: Callable[[], list[EventRecord]]


@pytest.fixture
def wired_copy(
    booted: FswExtension,
    station: FprimeStation,
    configuration: str,
    bus: list[tuple[int, bytes]],
    wire: Callable[..., Callable[..., int]],
) -> WiredCopy:
    """The test's booted copy wired to the bus, with its station, its step and its event drain.

    Args:
        booted: the test's copy, booted idle on the case's parameters.
        station: the station on it.
        configuration: the copy's configuration.
        bus: every role's bus message on its LabBusDriver port.
        wire: wires the copy to the bus.

    Returns:
        The copy, its station, its configuration, its step and its event drain.
    """

    def events() -> list[EventRecord]:
        """Drains the station's downlink as events.

        Returns:
            Every event downlinked since the last drain, oldest first.
        """
        return station.events([station.telemetry()])

    return WiredCopy(booted, station, configuration, wire(booted, configuration, bus), events)


class Booted(NamedTuple):
    """A configuration's deployment booted on parameters, and the ground station on it.

    Attributes:
        fsw: the copy, booted.
        station: the station on it, on the dictionary the build generated.
    """

    fsw: FswExtension
    station: FprimeStation


def _zero_parameters(configuration: str) -> dict[str, Any]:
    """Each algorithm instance's parameters of a configuration, every value zero, of its FPP shape.

    Args:
        configuration: the configuration.

    Returns:
        Each instance's `<Name>Parameters` tuple, by its qualified name.
    """
    from fsw.codegen.deployment import contract_model

    model = contract_model()
    return {
        instance.name: _parameters(model, instance.component, lambda count: [0.0] * count)
        for instance in _algorithm_instances(configuration)
    }


def _write_record(parameters: Mapping[str, Any], directory: Path) -> Path:
    """A case's parameter record, written as the ground writes it.

    Args:
        parameters: each instance's parameters tuple, by its qualified name.
        directory: where `run_0000.prm.json` is written.

    Returns:
        The record.
    """
    from ground import parameters as ground_parameters

    return ground_parameters.write(parameters, directory / "run_0000.prm.json")


def _dat(record: Path, configuration: str) -> str:
    """A record's `.dat`, made beside it as `lab.Adapter` makes it.

    Args:
        record: the case's record.
        configuration: the configuration, whose dictionary the `.dat` is made against.

    Returns:
        The `.dat`'s path, as `boot` takes it.
    """
    from ground import parameters as ground_parameters

    return str(ground_parameters.dat(record, _dictionary(configuration)))


def _copy(configuration: str) -> FswExtension:
    """A fresh copy of a configuration's deployment, not yet booted; skips without its build.

    Args:
        configuration: the configuration.

    Returns:
        The copy.
    """
    from lab.power_cycle import built, power_cycle

    if not built(configuration):
        pytest.skip(f"the F´ build of {configuration} is absent; run `just fsw`")
    return power_cycle(configuration)


def _booted_copy(configuration: str, parameters: Mapping[str, Any], case: Path) -> FswExtension:
    """A fresh copy of a configuration booted on parameters; skips without its build.

    Args:
        configuration: the configuration.
        parameters: tuples to fly, by the instance's qualified name, over every algorithm's zero.
        case: the directory the case's files are written in.

    Returns:
        The booted copy.
    """
    fsw = _copy(configuration)
    record = _write_record({**_zero_parameters(configuration), **parameters}, case)
    fsw.boot(_dat(record, configuration), _parameter_ids(configuration))
    return fsw


def _parameter_ids(configuration: str) -> list[int]:
    """Every parameter's ID in a configuration's dictionary, which `boot` holds valid.

    Args:
        configuration: the configuration.

    Returns:
        The IDs, sorted.
    """
    from fsw.codegen.dictionary import Dictionary

    return sorted(Dictionary(_dictionary(configuration)).parameters_by_id)


@pytest.fixture
def boot(tmp_path_factory: pytest.TempPathFactory) -> Callable[..., Booted]:
    """Boots a configuration's deployment on the parameters a test flies; skips without its build.

    Args:
        tmp_path_factory: makes each call's case directory.

    Returns:
        A function taking the configuration and, by an algorithm instance's qualified name, the
        `<Name>Parameters` tuples to fly, every other algorithm's zero, and giving the copy booted
        on them with its station. Each call makes a copy and a case directory of its own.
    """
    from fsw.codegen.dictionary import Dictionary
    from ground.fprime_station import FprimeStation

    def boot_on(configuration: str, parameters: Mapping[str, Any] = {}) -> Booted:
        """Powers a copy on, booted on the parameters.

        Args:
            configuration: the configuration.
            parameters: tuples to fly, by the instance's qualified name.

        Returns:
            The booted copy and its station.
        """
        fsw = _booted_copy(configuration, parameters, tmp_path_factory.mktemp("case"))
        return Booted(fsw, FprimeStation(fsw, Dictionary(_dictionary(configuration))))

    return boot_on


@pytest.fixture(scope="module")
def pinned_tag() -> str:
    """The F´ tag the justfile pins.

    Returns:
        The tag.
    """
    tag = subprocess.run(
        ["just", "--evaluate", "fprime_tag"], cwd=REPOSITORY, capture_output=True, text=True
    ).stdout.strip()
    assert tag
    return tag


@pytest.fixture
def decoded() -> Callable[[RadioEdge], list[tuple[str, int, Any]]]:
    """A drain of an edge's telemetry, each downlinked value as the edge decodes it.

    Returns:
        A function taking an edge, such as an `FprimeStation` or a `FrameRunner`, and giving
        each value downlinked since the edge's last drain as `(<instance>.<channel>, time tag in
        ns, value)`, oldest first by time tag.
    """

    def drain(edge: RadioEdge) -> list[tuple[str, int, Any]]:
        """Drains the edge's telemetry, each value decoded.

        Args:
            edge: the edge.

        Returns:
            Each value's channel name, time tag in ns and value, oldest first by time tag.
        """
        flat = [
            (name, int(t_ns), value)
            for name, (times, values) in edge.decode([edge.telemetry()]).items()
            for t_ns, value in zip(times, values, strict=True)
        ]
        return sorted(flat, key=lambda write: write[1])

    return drain


_LIBRARY_FRAMES = ("std::", "__gnu_cxx::", "Eigen::", "operator new")
"""Frames of library code that allocates for its caller; the allocation is attributed to the caller's frame."""

_TEST_EQUIPMENT_FRAMES = ("Pins::", "pybind11")
"""The pins' and pybind11's frames: test equipment, which may allocate."""


def _function_name(frame: str) -> str:
    """A frame's function from its qualified name on.

    The demangler opens a template specialisation's name with its return type
    (`void std::vector<...>::_M_range_insert<...>(...)`) and a thunk's with `... thunk to `; the qualified name
    starts after the last space outside brackets before its parameter list or an `operator`.

    Args:
        frame: a frame's function, as memray names it.

    Returns:
        The function's qualified name, its parameters and qualifiers.
    """
    depth = 0
    start = 0
    for at, char in enumerate(frame):
        if frame.startswith("operator", at) and (at == 0 or frame[at - 1] in ": "):
            break
        if char == "(" and depth == 0 and at > 0 and frame[at - 1] != " ":
            break
        if char in "<([":
            depth += 1
        elif char in ">)]":
            depth -= 1
        elif char == " " and depth == 0:
            start = at + 1
    return frame[start:]


def flight_frames(frames: list[str]) -> list[str]:
    """An allocation's C++ frames when the flight software made it, innermost first; else none.

    A frame's owner is read from its function's qualified name, after any return type the demangler puts first.

    Args:
        frames: the allocation's native stack, innermost first, each frame its function.

    Returns:
        Its C++ frames past the libraries', when the first is not test equipment. Python's own
        allocations have no C++ frame.
    """
    code = [(f, name) for f in frames if "::" in (name := _function_name(f)) and not name.startswith(_LIBRARY_FRAMES)]
    return [] if not code or code[0][1].startswith(_TEST_EQUIPMENT_FRAMES) else [f for f, _ in code]


class Allocations(NamedTuple):
    """What memray recorded while a function ran.

    Attributes:
        flight: each allocation the flight software made, as `<count> by <frame> < <caller> ...`, its innermost
            frames.
        by_operator_new: the allocations whose innermost frame is `operator new`, whoever made them.
    """

    flight: list[str]
    by_operator_new: int


def _read_allocations(capture: Path) -> Allocations:
    """The allocations a memray capture holds, classified.

    Args:
        capture: the capture file.

    Returns:
        The flight software's allocations in it, and the count of all allocations by `operator new`.
    """
    import memray

    found = []
    by_operator_new = 0
    with memray.FileReader(capture) as reader:
        for record in reader.get_allocation_records():
            if memray.AllocatorType(record.allocator).name in ("FREE", "MUNMAP", "PYMALLOC_FREE"):
                continue
            names = [frame[0] for frame in record.native_stack_trace()]
            if names and names[0].startswith("operator new"):
                by_operator_new += record.n_allocations
            if frames := flight_frames(names):
                found.append(f"{record.n_allocations} by " + " < ".join(frames[:4]))
    return Allocations(found, by_operator_new)


@pytest.fixture(scope="session")
def allocation_trace(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Fails every allocation test of the run when the trace cannot see allocations, so none passes on no allocation.

    Boots one fresh copy of the first built F´ configuration on zero parameters under memray. Boot allocates F´'s
    queues through `malloc` and the pins' and pybind11's strings and vectors through `new`, so a trace that reads no
    native F´ frame or sees no `new` has no verdict to give. What it answers depends on the build and the run, not on
    the configuration.

    Skipped under AddressSanitizer, whose `operator new` takes memory from its own allocator and not from the
    `malloc` memray hooks, so the trace would see no `new`; the coverage run measures the same build without it.

    Args:
        tmp_path_factory: makes the probe's case directory and trace.
    """
    from lab.power_cycle import built

    if hasattr(ctypes.CDLL(None), "__asan_init"):
        pytest.skip("AddressSanitizer's operator new does not call the malloc memray hooks; the coverage run measures")
    import memray

    configuration = next((c for c in fprime_configurations() if built(c)), None)
    if configuration is None:
        pytest.skip("no F´ build is present; run `just fsw`")
    directory = tmp_path_factory.mktemp("probe")
    capture = directory / "allocations.bin"
    with memray.Tracker(capture, native_traces=True):
        _booted_copy(configuration, {}, directory)
    allocations = _read_allocations(capture)

    missing = []
    if not any(" by Fw::" in a or " by Os::" in a for a in allocations.flight):
        missing.append(
            f"no F´ frame among boot's {len(allocations.flight)} flight allocations, so the trace reads no native frame"
        )
    if allocations.by_operator_new == 0:
        missing.append("no allocation by operator new, though the pins and pybind11 build strings and vectors there")
    if missing:
        pytest.fail(
            f"the trace cannot see allocations in {configuration}'s boot: {'; '.join(missing)}:"
            f" no allocation verdict in this run"
        )


@pytest.fixture
def flight_allocations(tmp_path: Path, allocation_trace: None) -> Callable[[Callable[[], object]], Allocations]:
    """The allocations made while a function runs, traced by memray.

    Args:
        tmp_path: where each trace is written.
        allocation_trace: holds that the trace sees allocations in this run, else skips or fails.

    Returns:
        A function taking a function of no arguments, running it, and giving what the trace recorded in it.
    """
    import memray

    captures = itertools.count()

    def traced(run: Callable[[], object]) -> Allocations:
        """Runs the function with native stacks traced.

        Args:
            run: the function.

        Returns:
            The flight software's allocations in it, and the count of all allocations by `operator new`.
        """
        capture = tmp_path / f"allocations_{next(captures)}.bin"
        with memray.Tracker(capture, native_traces=True):
            run()
        return _read_allocations(capture)

    return traced


@pytest.fixture
def holds() -> Callable[[Any, Mapping[str, Any]], None]:
    """An assertion that a tuple or a Basilisk payload holds values, its fields matched by name.

    Returns:
        A function taking a tuple or a payload and each field's expected values, by the field's
        name in any case. It checks every field of the first, naming the field on failure: its
        shape is the expected values', and its elements equal them.
    """

    def check(value: FppTuple | Payload, values: Mapping[str, Any]) -> None:
        """Checks each field of the value against the expected values of its name.

        Args:
            value: a tuple, or a Basilisk payload.
            values: the expected values, by field name, ignoring case; names the value lacks are
                not read.
        """
        fields = getattr(value, "_fields", None)
        names = fields if fields is not None else cast("type[Payload]", type(value)).__dtype__.names
        expected = {name.lower(): v for name, v in values.items()}
        for name in names:
            got, want = getattr(value, name), expected[name.lower()]
            assert np.shape(got) == np.shape(want), f"{name}: shape {np.shape(got)}"
            np.testing.assert_array_equal(got, want, err_msg=name)

    return check


@pytest.fixture
def python_command() -> Callable[[Role, object], Payload]:
    """The Python build's command for an actuator role.

    Returns:
        A function taking the role and its GNC struct's value, and giving the
        `messaging.<Name>Payload` the Python build's CDH-out and RIO-out make of it.
    """
    from fsw.python.cdh import outputs
    from fsw.python.rio.messages import writer

    def command(role: Role, icd_value: object) -> Payload:
        """The role's command, as the Python build makes it.

        Args:
            role: the actuator role.
            icd_value: the value written on the role's GNC output port.

        Returns:
            The payload.
        """
        [pair] = outputs.pairings([role])
        return writer(pair.bus)(outputs.converter(pair)(icd_value))

    return command


class MockActuationCase(NamedTuple):
    """The test mock `MockActuation` configuration's actuator, its command and a case record.

    Attributes:
        configuration: the configuration, `MockActuation`.
        role: its one role, an actuator's.
        command: the payload the Python build's CDH-out and RIO-out make of the mock's command.
        record: the case's parameter record, which the F´ build boots on.
    """

    configuration: str
    role: Role
    command: Any
    record: Path


@pytest.fixture
def mock_actuation(tmp_path: Path, python_command: Callable[[Role, object], Payload]) -> MockActuationCase:
    """`MockActuation`, whose one test mock sends a fixed command each step; skips unbuilt.

    Args:
        tmp_path: where the case's record is written.
        python_command: gives the Python build's command for a role.

    Returns:
        The configuration, its role, the command and the record.
    """
    from fsw.codegen import fpp_types
    from fsw.codegen.deployment import configuration_model
    from fsw.codegen.roles import taken
    from fsw.mock import MOCK
    from fsw.mock.actuator.actuator import Actuator
    from lab import built

    configuration = "MockActuation"
    if not built(configuration):
        pytest.skip(f"the F´ build of {configuration} is absent; run `just fsw`")
    fpp_types.load(MOCK)
    [role] = taken(configuration_model(configuration, contract=MOCK), configuration)
    command = python_command(role, Actuator(None).step(0.0)[0][0])
    record = _write_record(_zero_parameters(configuration), tmp_path)
    return MockActuationCase(configuration, role, command, record)


class AdapterAndStation(NamedTuple):
    """`MockActuation`'s adapter, booted, and the ground station on it.

    Attributes:
        adapter: the adapter, on the case's record.
        station: the station on it, on the adapter's dictionary.
    """

    adapter: Adapter
    station: FprimeStation


@pytest.fixture
def mock_adapter(tmp_path_factory: pytest.TempPathFactory) -> Callable[[str], AdapterAndStation]:
    """Boots a configuration of the test mocks' contract, `fsw.mock.MOCK`, through its adapter; skips unbuilt.

    Args:
        tmp_path_factory: makes each call's case directory.

    Returns:
        A function taking the configuration and giving its adapter, booted on a record of every parameter zero, and
        a station on it. Each call boots a copy and a case directory of its own.
    """
    from fsw.mock import MOCK
    from ground.fprime_station import FprimeStation
    from lab import Adapter, built

    def boot_mock(configuration: str) -> AdapterAndStation:
        """Boots the configuration's adapter.

        Args:
            configuration: the configuration.

        Returns:
            The adapter and the station.
        """
        if not built(configuration):
            pytest.skip(f"the F´ build of {configuration} is absent; run `just fsw`")
        record = _write_record(_zero_parameters(configuration), tmp_path_factory.mktemp("case"))
        adapter = Adapter(configuration, record, contract=MOCK)
        adapter.boot()
        return AdapterAndStation(adapter, FprimeStation(adapter, adapter.dictionary))

    return boot_mock


@pytest.fixture
def mock_actuation_adapter(
    mock_actuation: MockActuationCase, mock_adapter: Callable[[str], AdapterAndStation]
) -> AdapterAndStation:
    """`MockActuation`'s adapter, booted, and a station on it.

    Args:
        mock_actuation: the configuration, its role, the Python build's command and the record.
        mock_adapter: boots a test mock configuration's adapter.

    Returns:
        The adapter and the station.
    """
    return mock_adapter(mock_actuation.configuration)


class BusMessage(NamedTuple):
    """A bus struct and a Basilisk message of it.

    Attributes:
        struct: the bus struct, as `fsw.codegen.fpp_model` reads it.
        payload: the Basilisk payload the struct mirrors, its values set.
        values: each member's values by its FPP name, in the struct's order.
    """

    struct: Struct
    payload: Payload
    values: dict[str, list[Any]]


def _bus_message(name: str, struct: Struct, counter: Iterator[int]) -> BusMessage:
    """A message of a bus struct, each element of each member the next of 0.5, 1.5, 2.5, ...

    Args:
        name: the struct's qualified name.
        struct: the struct, as `fsw.codegen.fpp_model` reads it.
        counter: the counts, each used once.

    Returns:
        The message, its payload the `messaging.<Name>Payload` the struct mirrors.
    """
    from fsw.codegen.fields import DTYPES
    from fsw.payloads import payload_type

    payload = payload_type(name)()
    fields = {field.lower(): field for field in type(payload).__dtype__.names}
    values = {}
    for member in struct.members:
        assert member.size is not None, f"{name}.{member.name} is not an array"
        elements = [next(counter) + 0.5 for _ in range(member.size)]
        values[member.name] = np.array(elements, DTYPES[member.type]).tolist()
        setattr(payload, fields[member.name.lower()], values[member.name])
    return BusMessage(struct, payload, values)


def _role_messages(configuration: str) -> dict[str, BusMessage]:
    """A message for each sensor role a configuration takes, every value distinct across roles.

    Two roles of one bus struct get messages of their own, so a message delivered to the wrong
    role changes the result.

    Args:
        configuration: the configuration.

    Returns:
        Each role's message, by the role's name.
    """
    from fsw.codegen.deployment import configuration_model, contract_model
    from fsw.codegen.fpp_model import struct_named
    from fsw.codegen.roles import taken

    types = contract_model().types
    counter = itertools.count()
    return {
        role.role: _bus_message(role.bus, struct_named(types, role.bus), counter)
        for role in taken(configuration_model(configuration), configuration)
        if role.sensor
    }


@pytest.fixture
def bus_messages() -> dict[str, BusMessage]:
    """A message of every bus struct in `lab.bus_emulator.BUS`, every value distinct.

    Each element of each member of each struct takes the next of 0.5, 1.5, 2.5, ..., in its FPP
    type, so a field or element out of place changes the result. Each struct's payload is the
    `messaging.<Name>Payload` it mirrors, as `fsw.payloads.payload_type` gives it.

    Returns:
        Each struct's message, by its qualified name.
    """
    from fsw.codegen.fpp_model import Struct, read
    from lab.bus_emulator import BUS

    counter = itertools.count()
    return {
        name: _bus_message(name, struct, counter)
        for name, struct in read([BUS]).types.items()
        if name.startswith("Bus.") and isinstance(struct, Struct)
    }


class IcdMessage(NamedTuple):
    """A GNC struct's value.

    Attributes:
        value: the struct's `fsw.codegen.fpp_types` tuple, its members' values set.
        values: each member's values by its FPP name, in the struct's order.
    """

    value: Any
    values: dict[str, Any]


@pytest.fixture
def icd_messages() -> dict[str, IcdMessage]:
    """A value of every GNC struct a role the contract declares carries, every value distinct.

    Each element of each member of each struct takes the next of 0.5, 1.5, 2.5, ..., in its FPP
    type and shape, so a field or element out of place changes the result.

    Returns:
        Each struct's value, by its qualified name.
    """
    from fsw.codegen import fpp_types
    from fsw.codegen.deployment import contract_model
    from fsw.codegen.fields import form
    from fsw.codegen.fpp_model import struct_named
    from fsw.codegen.roles import roles

    model = contract_model()
    counter = itertools.count()
    messages = {}
    for name in dict.fromkeys(role.icd for role in roles(model)):
        values = {}
        for member in struct_named(model.types, name).members:
            shape, element = form(member, model.types)
            count = int(np.prod(shape, dtype=int))
            elements = [next(counter) + 0.5 for _ in range(count)]
            values[member.name] = np.array(elements, element).reshape(shape)
        value = fpp_types.named(name)(**{m: v.copy() for m, v in values.items()})
        messages[name] = IcdMessage(value, values)
    return messages


@pytest.fixture
def bus_by_role(configuration: str) -> dict[str, tuple[int, bytes]]:
    """Each sensor role's LabBusDriver port and its message's bytes, as the emulator writes them.

    The roles are the sensor roles the configuration takes, those its GNC sub-topology exposes
    (`fsw.codegen.roles.taken`), and each port is the one its deployment wires to the role's CDH
    input, read from its FPP. Each role's message is its own, as `messages_by_role` gives it.

    Args:
        configuration: the configuration.

    Returns:
        Each role's `(port, bytes)`, by the role's name.
    """
    from fsw.codegen.deployment import bus_port, configuration_model
    from fsw.codegen.roles import taken
    from lab.bus_emulator import serialize

    messages = _role_messages(configuration)
    return {
        role.role: (bus_port(configuration, role.input), serialize(messages[role.role].payload))
        for role in taken(configuration_model(configuration), configuration)
        if role.sensor
    }


@pytest.fixture
def messages_by_role(configuration: str) -> dict[str, Any]:
    """Each sensor role's bus message as a Basilisk payload, as WiseDynamics' host gives a build.

    The roles are the sensor roles the configuration takes (`fsw.codegen.roles.taken`), each with
    a message of its own, its values distinct from every other role's.

    Args:
        configuration: the configuration.

    Returns:
        Each role's payload, by the role's name.
    """
    return {role: message.payload for role, message in _role_messages(configuration).items()}


@pytest.fixture
def bus(bus_by_role: dict[str, tuple[int, bytes]]) -> list[tuple[int, bytes]]:
    """The bus one step takes: every sensor role's message bytes on its LabBusDriver port.

    Args:
        bus_by_role: each sensor role's port and bytes.

    Returns:
        `[(port, bytes)]`, a pair per sensor role the configuration takes.
    """
    return list(bus_by_role.values())


@pytest.fixture
def wire() -> Callable[..., Callable[..., int]]:
    """Wires a booted copy to the bus, its buffers sized to the bytes and bus structs they carry.

    Each port of a bus gets a receive buffer sized to its bytes, and each actuator role of the
    configuration a transmit buffer sized to its bus struct.

    Returns:
        A function of the copy, its configuration and a bus, `[(port, bytes)]`, giving its step:
        `step(t_ns, bus)` writes a bus of the same ports, by default the one wired, into the
        receive buffers and steps the copy, returning what the copy's `step` returns.
    """
    from fsw.codegen.deployment import bus_port, configuration_model
    from fsw.codegen.roles import taken
    from lab.bus_emulator import size

    def wire_to(fsw: FswExtension, configuration: str, bus: list[tuple[int, bytes]]) -> Callable[..., int]:
        """Makes the copy's buffers.

        Args:
            fsw: the copy, booted and not yet stepped.
            configuration: the copy's configuration.
            bus: each port and the bytes its receive buffer is sized to.

        Returns:
            The step.
        """
        buffers = {port: fsw.receive_buffer(port, len(data)) for port, data in bus}
        for role in taken(configuration_model(configuration), configuration):
            if not role.sensor:
                fsw.transmit_buffer(bus_port(configuration, role.output), size(role.bus))

        def step(t_ns: int, bus: list[tuple[int, bytes]] = bus) -> int:
            """Writes the bus into the receive buffers, then steps.

            Args:
                t_ns: ns, the step's time.
                bus: each port's bytes.

            Returns:
                The transmit buffers the step wrote, a bit per port.
            """
            for port, data in bus:
                buffers[port][:] = data
            return fsw.step(t_ns)

        return step

    return wire_to


def _algorithm_instances(configuration: str) -> tuple[Instance, ...]:
    """The GNC instances of an algorithm's component that a configuration holds.

    Args:
        configuration: the configuration.

    Returns:
        The instances, in `fsw.codegen.deployment.gnc_instances`' order.
    """
    from fsw.codegen.deployment import algorithm_components, gnc_instances

    algorithms = algorithm_components()
    return tuple(i for i in gnc_instances() if i.name.startswith(f"{configuration}.") and i.component in algorithms)


@pytest.fixture(scope="session")
def algorithm_instances() -> Callable[[str], tuple[Instance, ...]]:
    """Each configuration's GNC instances of an algorithm's component.

    Returns:
        A function taking a configuration and giving its algorithm instances, in
        `fsw.codegen.deployment.gnc_instances`' order.
    """
    return _algorithm_instances


@pytest.fixture(scope="module")
def case_parameters(fprime_configuration: str) -> dict[str, Any]:
    """Each algorithm instance's parameters in the deployment, every value zero, of its FPP shape.

    Args:
        fprime_configuration: the configuration.

    Returns:
        Each instance's `<Name>Parameters` tuple, by its qualified name.
    """
    return _zero_parameters(fprime_configuration)


def _parameters(model: Model, component: str, elements: Callable[[int], list[float]]) -> FppTuple:
    """A component's parameters tuple, each parameter of its FPP shape and type.

    Args:
        model: the contract's model.
        component: the component's qualified name.
        elements: gives a parameter's elements, flattened, from how many it has.

    Returns:
        The component's `<Name>Parameters` tuple.

    Raises:
        ValueError: a parameter is not a number or an array of them, naming it.
    """
    from fsw.codegen import fpp_types
    from fsw.codegen.fields import form
    from fsw.codegen.fpp_model import Member

    values = {}
    for parameter in model.components[component].parameters:
        shape, element = form(Member(parameter.name, parameter.type, None), model.types)
        if not isinstance(element, np.dtype):
            raise ValueError(f"{component}.{parameter.name} is {element}, not a number")
        count = int(np.prod(shape, dtype=int))
        values[parameter.name] = np.array(elements(count), element).reshape(shape).tolist()
    return fpp_types.parameters_from(fpp_types.named(f"{component}Parameters"), values)


@pytest.fixture(scope="module")
def rate_groups(configuration: str) -> list[str]:
    """The configuration's rate groups, its GNC sub-topology's `Svc.PassiveRateGroup` instances.

    Args:
        configuration: the configuration.

    Returns:
        Their unqualified names, sorted.
    """
    from fsw.codegen.deployment import configuration_model

    instances = configuration_model(configuration).instances
    return sorted(
        name.rsplit(".", 1)[-1]
        for name, instance in instances.items()
        if name.startswith(f"{configuration}.") and instance.component == "Svc.PassiveRateGroup"
    )


@pytest.fixture
def algorithm_parameters() -> dict[str, Any]:
    """Each algorithm component's parameters, every element distinct, of its FPP shape and type.

    The components are `fsw.codegen.deployment.algorithm_components`. Each element of each
    parameter takes the next of 0.5, 1.5, 2.5, ..., in its FPP type, so a parameter or element out
    of place shows; a parameter that is not a number or an array of them raises `ValueError`,
    naming it.

    Returns:
        Each component's `<Name>Parameters` tuple, by its qualified name.
    """
    from fsw.codegen.deployment import algorithm_components, contract_model

    model = contract_model()
    counter = itertools.count()
    return {
        name: _parameters(model, name, lambda count: [next(counter) + 0.5 for _ in range(count)])
        for name in sorted(algorithm_components())
    }


@pytest.fixture
def prm_record(case_parameters: dict[str, Any], tmp_path: Path) -> Path:
    """A case's parameter record, written as the ground writes it, in a case directory of its own.

    Args:
        case_parameters: each instance's parameters tuple, by its qualified name.
        tmp_path: the test's directory, which holds the case directory `case`.

    Returns:
        The record, `case/run_0000.prm.json`.
    """
    case = tmp_path / "case"
    case.mkdir()
    return _write_record(case_parameters, case)


@pytest.fixture
def prm(prm_record: Path, fprime_configuration: str) -> str:
    """The case's `.dat`, made beside its record as `lab.Adapter` makes it.

    Args:
        prm_record: the case's record.
        fprime_configuration: the configuration, whose dictionary the `.dat` is made against.

    Returns:
        The `.dat`'s path, as `boot` takes it.
    """
    return _dat(prm_record, fprime_configuration)


@pytest.fixture(scope="module")
def parameter_ids(fprime_configuration: str) -> list[int]:
    """Every parameter's ID in the configuration's dictionary, which `boot` holds valid.

    Args:
        fprime_configuration: the configuration.

    Returns:
        The IDs, sorted.
    """
    return _parameter_ids(fprime_configuration)


def _dictionary(configuration: str) -> Path:
    """A configuration's dictionary, skipping the test asking when `just fsw` has not built it.

    Args:
        configuration: the configuration.

    Returns:
        Its path.
    """
    from lab import dictionary_path

    path = dictionary_path(configuration)
    if not path.exists():
        pytest.skip(f"the F´ build of {configuration} is absent; run `just fsw`")
    return path
