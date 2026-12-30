"""FPP's types as named tuples, and the converters between them, on the contract and on a mock.

Needs the F´ framework clone `just _sync` fetches, not an F´ build.
"""

import re
from collections import namedtuple
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol

import numba
import numpy as np
import pytest
from Basilisk.architecture import messaging

from fsw.codegen import fpp_types
from fsw.codegen.deployment import (
    Contract,
    algorithm_components,
    configuration_model,
    framework_files,
)
from fsw.codegen.dictionary import Dictionary
from fsw.codegen.fpp_model import Instance, read
from fsw.codegen.fpp_types import Gnc, Svc, _build, converter, fields, named, parameters_from
from fsw.mock import edited

MOCK = """\
module Mock {

  enum Mode {
    idle
    running
  }

  array Vector3 = [3] F64

  struct Reading {
    rate: Vector3
    count: U32
    mode: Mode
  }

  array Rows = [2] Vector3

  struct Shapes {
    rows: Rows
    counts: [2] U16
  }

  struct Reordered {
    mode: Mode
    rate: Vector3
  }

  struct ModeOnly {
    mode: Mode
  }

  port ReadingPort(reading: Reading)

  port Gain(value: F64)

  port Pair(a: F64, b: F64)

  passive component Spinner {
    output port readingOut: ReadingPort
    output port gainOut: Gain
    command recv port cmdIn
    command reg port cmdRegOut
    command resp port cmdResponseOut
    telemetry port tlmOut
    time get port timeCaller
    param get port prmGetOut
    param set port prmSetOut

    telemetry speed: F64
    telemetry mode: Mode

    param gain: F64 default 2.0
    param mounting: Rows
    param startMode: Mode default Mode.running
    param count: U32
  }

}
"""


class _Reading(Protocol):
    """The mock's `Reading` tuple, as the compiled function reads it.

    Attributes:
        rate: its rate.
        count: its count.
    """

    rate: np.ndarray
    count: int


def _mock(directory: Path, mock: str = MOCK) -> dict[str, SimpleNamespace]:
    """The mock's types, its component an algorithm's.

    Args:
        directory: where `Mock.fpp` is written.
        mock: the mock's FPP.

    Returns:
        The namespaces `_build` makes, by top-level module.
    """
    algorithm = directory / "Mock.fpp"
    algorithm.write_text(mock)
    return _build(read([*framework_files(), algorithm]), {algorithm})


@pytest.fixture(scope="module")
def mock(tmp_path_factory: pytest.TempPathFactory) -> SimpleNamespace:
    """The mock's namespace, built once.

    Args:
        tmp_path_factory: where the mock is written.

    Returns:
        Module `Mock`'s namespace.
    """
    return _mock(tmp_path_factory.mktemp("mock"))["Mock"]


def test_a_struct_s_tuple_has_no_defaults(mock: SimpleNamespace) -> None:
    """A struct's tuple is built from every field.

    Args:
        mock: the mock's namespace.
    """
    with pytest.raises(TypeError, match="count"):
        mock.Reading(rate=np.zeros(3))


def test_telemetry_and_outputs_default_to_none_and_written_telemetry_is_not(
    mock: SimpleNamespace,
) -> None:
    """Every telemetry field and every output port, one field each, defaults to None.

    Args:
        mock: the mock's namespace.
    """
    speed = np.float64(3.5)

    telemetry = mock.SpinnerTelemetry(speed=speed)

    assert telemetry.speed is speed
    assert telemetry.mode is None
    assert mock.SpinnerTelemetry() == (None, None)
    assert mock.SpinnerTelemetry._fields == ("speed", "mode")
    assert mock.SpinnerOutputs._fields == ("readingOut", "gainOut")
    assert mock.SpinnerOutputs() == (None, None)


def test_only_an_algorithm_s_component_gets_tuples() -> None:
    """A framework component, which no algorithm file defines, has none."""
    assert not hasattr(Svc, "CommandDispatcherTelemetry")
    assert not hasattr(Gnc, "Vector3")


def test_a_tuple_and_its_arrays_pass_into_numba(mock: SimpleNamespace) -> None:
    """A tuple and its arrays are numba arguments.

    Args:
        mock: the mock's namespace.
    """
    reading = mock.Reading(rate=np.full(3, 2.0), count=4, mode="running")

    @numba.njit
    def total(r: _Reading) -> float:
        """The sum of a reading's rate and its count.

        Args:
            r: the reading.

        Returns:
            The sum.
        """
        return r.rate.sum() + r.count

    assert total(reading) == pytest.approx(10.0)


def test_a_parameter_has_a_default_only_when_fpp_gives_one(mock: SimpleNamespace) -> None:
    """Required parameters come first, in FPP's order, then the defaulted ones; missing one raises.

    Args:
        mock: the mock's namespace.
    """
    parameters = mock.SpinnerParameters

    assert parameters._fields == ("mounting", "count", "gain", "startMode")
    built = parameters(mounting=np.zeros((2, 3)), count=4)
    assert built.gain == 2.0
    assert built.startMode == "running"
    with pytest.raises(TypeError, match="count"):
        parameters(mounting=np.zeros((2, 3)))


def test_parameters_from_plain_values_makes_each_array_of_its_fpp_shape_and_type(
    mock: SimpleNamespace,
) -> None:
    """JSON-shaped values become the tuple: lists to fresh arrays, scalars as given, defaults kept.

    Args:
        mock: the mock's namespace.
    """
    built = parameters_from(mock.SpinnerParameters, {"mounting": [[1, 2, 3], [4, 5, 6]], "count": 4})

    assert type(built) is mock.SpinnerParameters
    assert np.asarray(built.mounting).shape == (2, 3)
    assert np.asarray(built.mounting).dtype == np.float64
    np.testing.assert_array_equal(built.mounting, [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
    assert built.count == 4
    assert built.gain == 2.0


def test_parameters_from_refuses_an_array_of_another_shape_naming_it(mock: SimpleNamespace) -> None:
    """A value whose shape is not the field's FPP shape fails, naming the field.

    Args:
        mock: the mock's namespace.
    """
    with pytest.raises(ValueError, match=r"Mock\.Spinner\.mounting is \(2, 3\), but its value is \(2,\)"):
        parameters_from(mock.SpinnerParameters, {"mounting": [1.0, 2.0], "count": 4})


def test_a_converter_copies_arrays_and_passes_scalars_and_enum_names(mock: SimpleNamespace) -> None:
    """Array fields become fresh arrays of the FPP shape and type; scalars and enum names pass.

    An array of arrays keeps its nested shape, and an inline array its element's type.

    Args:
        mock: the mock's namespace.
    """
    source = mock.Reading(rate=[1, 2, 3], count=4, mode="running")

    converted = converter(mock.Reading, mock.Reading)(source)

    assert converted.rate.dtype == np.dtype("float64")
    assert converted.rate.tolist() == [1.0, 2.0, 3.0]
    assert converted.count == 4
    assert converted.mode == "running"

    shaped = converter(mock.Shapes, mock.Shapes)(mock.Shapes(rows=[[1, 2, 3], [4, 5, 6]], counts=[7, 8]))

    assert shaped.rows.shape == (2, 3)
    assert shaped.rows.dtype == np.dtype("float64")
    assert shaped.counts.dtype == np.dtype("uint16")
    assert shaped.counts.tolist() == [7, 8]


def test_an_uncopied_conversion_takes_each_field_s_own_value_by_name(mock: SimpleNamespace) -> None:
    """With `copy` false, each target field is its source namesake's value itself, whatever the order.

    `Reordered` takes `Reading`'s fields in another order, and `ModeOnly` its last one alone.

    Args:
        mock: the mock's namespace.
    """
    source = mock.Reading(rate=np.array([1.0, 2.0, 3.0]), count=4, mode="running")

    reordered = converter(mock.Reading, mock.Reordered, copy=False)(source)
    alone = converter(mock.Reading, mock.ModeOnly, copy=False)(source)

    assert reordered == mock.Reordered(mode="running", rate=source.rate), reordered
    assert reordered.rate is source.rate, "the array was copied"
    assert alone == mock.ModeOnly(mode="running"), alone


def test_a_converter_refuses_a_value_of_another_tuple_naming_both(mock: SimpleNamespace) -> None:
    """A struct's tuple is read by position, so a value not of the source tuple raises.

    Args:
        mock: the mock's namespace.
    """
    Reading = namedtuple("Reading", ["mode", "count", "rate"])

    with pytest.raises(TypeError, match="a Reading, not the struct's tuple Mock.Reading"):
        converter(mock.Reading, mock.Reordered, copy=False)(Reading("running", 4, np.zeros(3)))


def test_a_converter_is_planned_once_per_source_and_target() -> None:
    """The same source and target give the same converter."""
    bus, icd = named("Bus.ImuSensorMsg"), named("Gnc.ImuReading")

    assert converter(bus, icd) is converter(bus, icd)


@pytest.mark.parametrize(
    ("source", "target", "match"),
    [
        ("Reading", "SpinnerTelemetry", "SpinnerTelemetry"),
        (messaging.IMUSensorMsgPayload, "Reading", "IMUSensorMsgPayload"),
    ],
    ids=["not-a-struct", "basilisk-payload"],
)
def test_a_converter_is_only_between_structs_tuples_naming_what_is_not_one(
    mock: SimpleNamespace, source: str | type, target: str, match: str
) -> None:
    """No converter is built between other than structs' tuples, naming what is not one.

    The target must be a struct's tuple, which telemetry is not; nor is a Basilisk payload, which
    RIO reads, `fsw.python.rio.messages`.

    Args:
        mock: the mock's namespace.
        source: the source, a mock tuple by name or a Basilisk payload.
        target: the target, a mock tuple by name.
        match: what the refusal names.
    """
    source_type = getattr(mock, source) if isinstance(source, str) else source

    with pytest.raises(ValueError, match=match):
        converter(source_type, getattr(mock, target))


@pytest.mark.parametrize(
    ("port", "replacement"),
    [
        ("output port gainOut: Gain", "output port gainOut: Pair"),
        ("output port gainOut: Gain", "output port gainOut: [2] Gain"),
        ("output port gainOut: Gain", "output port gainOut: serial"),
    ],
    ids=["two arguments", "port array", "serial"],
)
def test_an_output_port_that_is_not_one_value_fails_generation_naming_it(
    tmp_path: Path, port: str, replacement: str
) -> None:
    """An output port with other than one argument, or an array of ports, has no field.

    Args:
        tmp_path: where the seeded mock is written.
        port: the mock's line seeded.
        replacement: the seeded line.
    """
    with pytest.raises(ValueError, match="gainOut"):
        _mock(tmp_path, edited(MOCK, (port, replacement)))


def test_each_gnc_instance_s_tuples_name_its_dictionary_s_channels_parameters_and_ports(
    configuration: str, algorithm_instances: Callable[[str], tuple[Instance, ...]]
) -> None:
    """Each algorithm instance's telemetry tuple writes exactly its dictionary's channels.

    Its parameters tuple holds the dictionary's parameters, and its outputs tuple its component's
    output ports, so a write named for a field is a channel the ground can pack.

    Args:
        configuration: the configuration.
        algorithm_instances: gives a configuration's algorithm instances.
    """
    dictionary = Dictionary.from_sub_topology(configuration)
    components = configuration_model(configuration).components
    instances = algorithm_instances(configuration)
    assert instances
    for instance in instances:
        short = instance.name.rsplit(".", 1)[-1]
        component = instance.component
        channels = dictionary.entries(short)["channels"]
        parameters = [p.name.removeprefix(f"{short}.") for p in dictionary.parameters_by_id.values()]
        ports = [p.name for p in components[component].outputs]
        assert sorted(named(f"{component}Telemetry")._fields) == sorted(channels), instance.name
        assert sorted(named(f"{component}Parameters")._fields) == sorted(parameters), instance.name
        assert list(named(f"{component}Outputs")._fields) == ports, instance.name


LOADED = """\
module MockLoaded {

  struct Sample {
    value: F64
  }

  passive component Probe {
    command recv port cmdIn
    command reg port cmdRegOut
    command resp port cmdResponseOut
    telemetry port tlmOut
    time get port timeCaller
    param get port prmGetOut
    param set port prmSetOut

    telemetry level: F64

    param gain: F64
  }

}
"""
"""A mock contract's algorithm: a module of its own, sharing no name with the repository's."""


def _contract(directory: Path, algorithm: str) -> Contract:
    """A contract of one algorithm file, with no GNC sub-topology.

    Args:
        directory: where the algorithm's `.fpp` and the empty GNC directory are written.
        algorithm: the algorithm's FPP.

    Returns:
        The contract.
    """
    path = directory / "Algorithm.fpp"
    path.write_text(algorithm)
    (directory / "gnc").mkdir()
    return Contract((path,), directory / "gnc")


def test_a_loaded_contract_s_tuples_resolve_and_the_repository_s_stay_as_they_are(
    tmp_path: Path,
) -> None:
    """After `load`, the contract's names resolve; the repository's namespaces and exports do not.

    Args:
        tmp_path: where the contract is written.
    """
    gnc, exports = dict(vars(Gnc)), list(fpp_types.__all__)

    fpp_types.load(_contract(tmp_path, LOADED))

    parameters = named("MockLoaded.ProbeParameters")
    assert parameters._fields == ("gain",)
    assert parameters.component == "MockLoaded.Probe"
    assert named("MockLoaded.ProbeTelemetry")._fields == ("level",)
    assert named("MockLoaded.Sample")._fields == ("value",)
    assert parameters_from(parameters, {"gain": 2.5}) == parameters(gain=2.5)
    assert dict(vars(Gnc)) == gnc
    assert fpp_types.__all__ == exports
    assert not hasattr(fpp_types, "MockLoaded")


def test_a_contract_redefining_a_generated_name_is_refused_naming_it(tmp_path: Path) -> None:
    """An algorithm component of the repository, defined again otherwise, raises naming it.

    Args:
        tmp_path: where the contract is written.
    """
    name = sorted(algorithm_components())[0]
    module, component = name.rsplit(".", 1)
    redefined = f"module {module} {{\n  passive component {component} {{\n  }}\n}}\n"

    with pytest.raises(ValueError, match=re.escape(name)):
        fpp_types.load(_contract(tmp_path, redefined))


def test_a_contract_s_new_name_in_an_existing_module_leaves_that_module_s_namespace_as_it_is(
    tmp_path: Path,
) -> None:
    """A struct a contract adds to a module the repository's has resolves, and the module does not.

    Args:
        tmp_path: where the contract is written.
    """
    gnc = dict(vars(Gnc))

    fpp_types.load(_contract(tmp_path, "module Gnc {\n  struct MockAdded {\n    value: F64\n  }\n}\n"))

    assert named("Gnc.MockAdded")._fields == ("value",)
    assert not hasattr(Gnc, "MockAdded")
    assert dict(vars(Gnc)) == gnc


def test_a_loaded_contract_makes_tuples_only_for_the_names_it_adds(tmp_path: Path) -> None:
    """A struct already held keeps its tuple: the one new struct is all `load` registers.

    Args:
        tmp_path: where the contract is written.
    """
    before = set(fpp_types._STRUCTS)

    fpp_types.load(_contract(tmp_path, "module MockHeld {\n  struct Fresh {\n    value: F64\n  }\n}\n"))

    assert set(fpp_types._STRUCTS) - before == {named("MockHeld.Fresh")}


def test_fields_refuses_a_target_that_is_not_a_struct_s_tuple_naming_it(mock: SimpleNamespace) -> None:
    """Planning a conversion into a component's telemetry tuple raises, naming the tuple.

    Args:
        mock: the mock's namespace.
    """
    with pytest.raises(ValueError, match="SpinnerTelemetry is not a struct's tuple"):
        fields(mock.Reading, mock.SpinnerTelemetry)


def test_a_struct_in_a_nested_module_resolves_by_its_qualified_name(tmp_path: Path) -> None:
    """`named` walks each module of a qualified name, so a struct two modules deep is found.

    Args:
        tmp_path: where the contract is written.
    """
    fpp_types.load(
        _contract(tmp_path, "module MockNested {\n  module Inner {\n    struct Deep {\n      v: F64\n    }\n  }\n}\n")
    )

    fields = named("MockNested.Inner.Deep")._fields
    assert fields == ("v",), f"MockNested.Inner.Deep resolves to a tuple of fields {fields}, not ('v',)"


def test_a_later_contract_s_name_in_a_nested_module_an_earlier_one_made_joins_it(tmp_path: Path) -> None:
    """Both contracts' structs resolve in the nested module they share.

    Args:
        tmp_path: where the contracts are written.
    """
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()

    fpp_types.load(
        _contract(first, "module MockShared {\n  module Inner {\n    struct One {\n      v: F64\n    }\n  }\n}\n")
    )
    fpp_types.load(
        _contract(second, "module MockShared {\n  module Inner {\n    struct Two {\n      w: F64\n    }\n  }\n}\n")
    )

    one, two = named("MockShared.Inner.One")._fields, named("MockShared.Inner.Two")._fields
    assert one == ("v",), f"the earlier contract's MockShared.Inner.One has fields {one}, not ('v',)"
    assert two == ("w",), f"the later contract's MockShared.Inner.Two has fields {two}, not ('w',)"


@pytest.mark.parametrize(
    ("suffix", "fpp"),
    [
        ("Telemetry", "module {module} {{\n  struct {tuple} {{\n    value: F64\n  }}\n}}\n"),
        (
            "Parameters",
            "module {module} {{\n  module {tuple} {{\n    struct Probe {{\n      value: F64\n    }}\n  }}\n}}\n",
        ),
    ],
    ids=["struct-named-as-a-held-tuple", "module-named-as-a-held-tuple"],
)
def test_a_later_contract_s_name_a_held_module_already_has_keeps_the_held_value(
    tmp_path: Path, suffix: str, fpp: str
) -> None:
    """A name of a later contract that lands on a held tuple, as a struct or a module, leaves the held tuple.

    Args:
        tmp_path: where the contract is written.
        suffix: the held tuple's name after its component's: each row has its own.
        fpp: the contract's FPP, with the module and the tuple's name to fill in.
    """
    name = sorted(algorithm_components())[0]
    module, component = name.rsplit(".", 1)
    qualified = f"{name}{suffix}"
    held = named(qualified)

    fpp_types.load(_contract(tmp_path, fpp.format(module=module, tuple=component + suffix)))
    resolved = named(qualified)

    assert resolved is held, (
        f"{qualified} resolves to {resolved!r} (fields {getattr(resolved, '_fields', None)}), "
        f"not the held tuple's fields {held._fields}"
    )
