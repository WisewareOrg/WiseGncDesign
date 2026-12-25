"""The dictionary against a mock component's, generated from FPP alone: names and types.

Needs the F´ framework clone `just _sync` fetches. Holding each GNC instance's generated dictionary
to WiseFsw's also needs the deployment `just fsw` builds, and skips without it.
"""

import json
import re
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import pytest

from conftest import render_mock_dictionary
from fsw.codegen.dictionary import Channel, Dictionary, StringChannel, unqualified
from fsw.codegen.fpp_model import Instance
from fsw.mock import ARGS, MOCK


def test_from_component_writes_nothing_beside_the_model_and_generates_once_per_content(tmp_path: Path) -> None:
    """The deployment is never written in the model's directory; a second call is the cached one.

    Args:
        tmp_path: where the mock's model is written.
    """
    first = render_mock_dictionary(tmp_path)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["Extra.fppi", "Mock.fpp"]
    assert render_mock_dictionary(tmp_path) is first
    assert first.metadata["deploymentName"] == "PyMock.PyMock"


def test_from_component_regenerates_when_a_group_beside_the_model_changes(tmp_path: Path) -> None:
    """An edited `.fppi` the component includes gives a new dictionary with the edit.

    Args:
        tmp_path: where the mock's model is written.
    """
    before = render_mock_dictionary(tmp_path)

    after = render_mock_dictionary(tmp_path, extra=(("extra", "other"),))

    assert after is not before
    assert "other" in after.entries("mock")["channels"]
    assert "extra" not in after.entries("mock")["channels"]


def test_from_component_raises_with_the_tool_s_error_for_a_bad_model(tmp_path: Path) -> None:
    """A model `fpp-to-dict` rejects raises, naming the component and carrying the tool's stderr.

    Args:
        tmp_path: where the mock's model is written.
    """
    with pytest.raises(RuntimeError, match=r"(?s)rejected Mock\.Mock.*symbol Missing"):
        render_mock_dictionary(tmp_path, ("telemetry count: U8", "telemetry count: Missing"))


def test_arguments_are_typed_as_f_prime_s_handler_gets_them(mock_dictionary: Dictionary) -> None:
    """An F32 as F32 holds it, a bool as a bool, an enum by name, an array as an array.

    Args:
        mock_dictionary: the mock's dictionary.
    """
    args = mock_dictionary.arguments("mock.setMock", ARGS)

    assert list(args) == ["gain", "enabled", "mode", "offset", "mounting", "count"]
    assert args["gain"] == float(np.float32(0.1))
    assert args["gain"] != 0.1
    assert args["enabled"] is True
    assert args["mode"] == "fast"
    assert isinstance(args["offset"], np.ndarray)
    np.testing.assert_array_equal(args["offset"], ARGS["offset"])
    np.testing.assert_array_equal(args["mounting"], ARGS["mounting"])
    assert args["count"] == 7


FLOAT32_MAX = float(np.finfo(np.float32).max)
"""The greatest F32, as a Python float."""

FLOAT32_OVERFLOW = FLOAT32_MAX + 2.0**103
"""The least value that rounds to an infinity in F32: the greatest plus half an ulp."""

FLOAT64_MAX = float(np.finfo(np.float64).max)
"""The greatest F64."""

TEXT_SIZE = 256
"""The size in bytes of `label`'s text, F´'s default string size."""

BASE = {
    "mock.setMock": ARGS,
    "mock.bounds": {"i16": 0, "i32": 0, "u32": 0},
    "mock.label": {"note": ""},
}
"""Each command's full arguments, which a row overrides one of."""


class Bound(NamedTuple):
    """A type's least and greatest value in one parameter.

    Attributes:
        label: the type.
        command: the command whose parameter holds it.
        param: the parameter.
        least: the type's least value.
        greatest: the type's greatest value.
    """

    label: str
    command: str
    param: str
    least: Any
    greatest: Any


BOUNDS = [
    Bound("U8", "mock.setMock", "count", 0, 255),
    Bound("I16", "mock.bounds", "i16", -(2**15), 2**15 - 1),
    Bound("I32", "mock.bounds", "i32", -(2**31), 2**31 - 1),
    Bound("U32", "mock.bounds", "u32", 0, 2**32 - 1),
    Bound("F32", "mock.setMock", "gain", -FLOAT32_MAX, FLOAT32_MAX),
    Bound("F64-array", "mock.setMock", "offset", np.full(3, -FLOAT64_MAX), np.full(3, FLOAT64_MAX)),
    Bound("enum", "mock.setMock", "mode", "slow", "fast"),
    Bound("text", "mock.label", "note", "", "x" * (TEXT_SIZE - 2) + "é"),
]
"""Each type's least and greatest value."""


def _past(row: Bound) -> dict[str, Any]:
    """The values just past a type's least and greatest, for a type that has such values.

    Args:
        row: the type's bounds.

    Returns:
        By `least` or `greatest`: an integer's value one past, F32's value that rounds to an
        infinity, text one byte longer than it holds; none for F64 or an enumeration.
    """
    match row.label:
        case "U8" | "I16" | "I32" | "U32":
            return {"least": row.least - 1, "greatest": row.greatest + 1}
        case "F32":
            return {"least": -FLOAT32_OVERFLOW, "greatest": FLOAT32_OVERFLOW}
        case "text":
            return {"greatest": row.greatest + "x"}
        case _:
            return {}


class Refused(NamedTuple):
    """Arguments that do not fit, and what the refusal names.

    Attributes:
        label: the row's name.
        command: the command.
        args: its arguments.
        match: what the error names, as a pattern.
    """

    label: str
    command: str
    args: Mapping[str, Any]
    match: str


PAST = [
    Refused(
        f"{row.label}-past-{end}",
        row.command,
        BASE[row.command] | {row.param: value},
        rf"{re.escape(row.command)} parameter {row.param}",
    )
    for row in BOUNDS
    for end, value in _past(row).items()
]
"""Each value just past a type's least or greatest, in the arguments that hold it."""

REFUSED = [
    Refused("missing", "mock.setMock", {k: v for k, v in ARGS.items() if k != "mode"}, r"takes \[[^\]]*\].*\bmode\b"),
    Refused("extra", "mock.setMock", ARGS | {"extra": 1}, r"takes \[[^\]]*\].*\bextra\b"),
    Refused("short-array", "mock.setMock", ARGS | {"offset": [1.0, 2.0]}, "parameter offset"),
    Refused("wrong-kind", "mock.setMock", ARGS | {"gain": "fast"}, r"mock\.setMock parameter gain"),
    Refused("enum-lacking", "mock.setMock", ARGS | {"mode": "medium"}, r"mock\.setMock parameter mode"),
    Refused("text-nul", "mock.label", {"note": "a\0b"}, r"mock\.label parameter note"),
    *PAST,
]
"""Each way arguments do not fit: the classes, and each value just past a type's bounds."""


@pytest.fixture(scope="module")
def bounds_dictionary(tmp_path_factory: pytest.TempPathFactory) -> Dictionary:
    """The mock's dictionary, rendered once, with a command of an I16, an I32 and a U32.

    Args:
        tmp_path_factory: makes the directory the mock is written into.

    Returns:
        The dictionary.
    """
    label = "sync command label(note: string)"
    return render_mock_dictionary(
        tmp_path_factory.mktemp("bounds"),
        (label, f"{label}\n    sync command bounds(i16: I16, i32: I32, u32: U32)"),
    )


class TestArguments:
    """`Dictionary.arguments`, which both builds type an operator's values with."""

    @pytest.mark.parametrize("end", ["least", "greatest"])
    @pytest.mark.parametrize("row", BOUNDS, ids=[row.label for row in BOUNDS])
    def test_each_type_s_least_and_greatest_value_is_typed_as_given(
        self, bounds_dictionary: Dictionary, row: Bound, end: str
    ) -> None:
        """A value at the least or greatest its type holds is typed to the same value.

        Args:
            bounds_dictionary: the mock's dictionary with the `bounds` command.
            row: the type's bounds.
            end: which of them is typed.
        """
        value = getattr(row, end)

        typed = bounds_dictionary.arguments(row.command, BASE[row.command] | {row.param: value})

        np.testing.assert_array_equal(typed[row.param], value, err_msg=f"{row.label} comes back as given")

    @pytest.mark.parametrize("case", REFUSED, ids=[case.label for case in REFUSED])
    def test_an_argument_that_does_not_fit_is_refused_naming_it(
        self, bounds_dictionary: Dictionary, case: Refused
    ) -> None:
        """Arguments missing, undeclared, of the wrong kind or outside the type raise naming what.

        Args:
            bounds_dictionary: the mock's dictionary with the `bounds` command.
            case: the arguments and what the error names.
        """
        with pytest.raises(ValueError, match=case.match):
            bounds_dictionary.arguments(case.command, case.args)


def test_a_mistyped_name_is_refused_naming_it(mock_dictionary: Dictionary) -> None:
    """A channel or command the dictionary lacks raises `KeyError` naming it.

    Args:
        mock_dictionary: the mock's dictionary.
    """
    with pytest.raises(KeyError, match="'mock.gian'"):
        mock_dictionary.channel("mock.gian")
    with pytest.raises(KeyError, match="'mock.setTyo'"):
        mock_dictionary.arguments("mock.setTyo", ARGS)


def test_values_in_the_channel_s_type_come_back_in_one_batch_with_their_units(
    mock_dictionary: Dictionary,
) -> None:
    """A bool comes back 1.0 from F´'s true byte; units are the format's; a channel is found by ID.

    Args:
        mock_dictionary: the mock's dictionary.
    """
    mock = mock_dictionary
    offset, mounting = mock.channel("mock.offset"), mock.channel("mock.mounting")

    assert mock.channel("mock.enabled").from_raw(np.array([0xFF, 0], "u1")).tolist() == [1.0, 0.0]
    assert [offset.units, mounting.units, mock.channel("mock.extra").units] == ["m", "", "s"]
    assert mock.channels_by_id[offset.id] is offset


def test_a_channel_s_units_follow_its_placeholder_whatever_the_placeholder_holds(tmp_path: Path) -> None:
    """A format spec inside the placeholder does not lose the units.

    Args:
        tmp_path: where the mock's model is written.
    """
    mock = render_mock_dictionary(tmp_path, ('format "{} rad"', 'format "{.3f} rad"'))

    assert mock.channel("mock.gain").units == "rad"


def test_an_instance_s_commands_are_its_entries_commands_in_the_dictionary_s_order(
    mock_dictionary: Dictionary,
) -> None:
    """`commands` names exactly the commands `entries` lists, each the dictionary's `command`.

    Args:
        mock_dictionary: the mock's dictionary.
    """
    mock = mock_dictionary

    commands = mock.commands("mock")

    assert commands
    assert {c.name for c in commands} == {f"mock.{n}" for n in mock.entries("mock")["commands"]}
    assert all(mock.command(c.name) is c for c in commands)


def test_an_enum_value_that_is_no_constant_fails_naming_the_channel(mock_dictionary: Dictionary) -> None:
    """A raw enum value outside the enum's constants raises, naming the channel.

    Args:
        mock_dictionary: the mock's dictionary.
    """
    with pytest.raises(ValueError, match=r"channel mock\.mode has no constant 7"):
        mock_dictionary.channel("mock.mode").from_raw(np.array([7], ">i4"))


def test_written_values_are_held_to_the_channel_s_type(mock_dictionary: Dictionary) -> None:
    """Values a Python algorithm writes come back as the serialized ones do, an F32 rounded.

    Args:
        mock_dictionary: the mock's dictionary.
    """
    mock = mock_dictionary
    offset = mock.channel("mock.offset")

    np.testing.assert_array_equal(offset.pack_many([np.array([1.0, 2.0, 3.0]), [4, 5, 6]]), [[1, 2, 3], [4, 5, 6]])
    np.testing.assert_array_equal(mock.channel("mock.mounting").pack_many([ARGS["mounting"]])[0], ARGS["mounting"])
    assert mock.channel("mock.enabled").pack_many([True, False]).tolist() == [1.0, 0.0]
    assert mock.channel("mock.mode").pack_many(["slow"]).tolist() == ["slow"]
    assert mock.channel("mock.count").pack_many([np.uint8(7), 255, 0]).tolist() == [7.0, 255.0, 0.0]
    assert mock.channel("mock.gain").pack_many([2, 0.1]).tolist() == [2.0, float(np.float32(0.1))]
    assert offset.pack_many([]).shape == (0, 3)
    assert mock.channel("mock.mode").pack_many([]).shape == (0,)


@pytest.mark.parametrize(
    ("channel", "values"),
    [
        ("mock.gain", [0.5, None]),
        ("mock.gain", [True]),
        ("mock.offset", [[1.0, 2.0]]),
        ("mock.offset", [[1.0, 2.0, 3.0], [1.0, 2.0]]),
        ("mock.count", [1.5]),
        ("mock.count", [300]),
        ("mock.count", [-1]),
        ("mock.count", [2**70]),
        ("mock.enabled", [1]),
        ("mock.mode", ["standby"]),
        ("mock.mode", [None]),
    ],
    ids=[
        "none",
        "bool-to-float",
        "short-vector",
        "ragged",
        "float-to-integer",
        "above-u8",
        "below-u8",
        "above-i64",
        "integer-to-bool",
        "no-constant",
        "none-to-enum",
    ],
)
def test_a_written_value_that_will_not_fit_fails_naming_the_channel(
    mock_dictionary: Dictionary, channel: str, values: list
) -> None:
    """A value F´'s packing would reject fails the batch, naming the channel.

    Args:
        mock_dictionary: the mock's dictionary.
        channel: the channel written.
        values: its writes, one of them bad.
    """
    with pytest.raises(ValueError, match=rf"channel {channel} "):
        mock_dictionary.channel(channel).pack_many(values)


def test_a_channel_of_a_type_not_coded_is_refused_at_load_naming_channel_and_type(tmp_path: Path) -> None:
    """A struct channel fails the dictionary's load, naming the channel and its type.

    Args:
        tmp_path: where the mock's model is written.
    """
    with pytest.raises(ValueError, match=r"channel mock\.count has type Mock\.Pair"):
        render_mock_dictionary(
            tmp_path,
            ("  passive", "  struct Pair { a: F64, b: F64 }\n\n  passive"),
            ("telemetry count: U8", "telemetry count: Pair"),
        )


@pytest.mark.parametrize(
    "element",
    ["Mode", "bool"],
    ids=["enum", "bool"],
)
def test_a_channel_that_is_an_array_of_enums_or_booleans_is_refused_at_load_naming_channel_and_type(
    tmp_path: Path, element: str
) -> None:
    """An array of enums or of `bool` is not coded, so it fails the dictionary's load, naming both.

    Args:
        tmp_path: where the mock's model is written.
        element: the array's element type.
    """
    with pytest.raises(ValueError, match=r"channel mock\.count has type Mock\.Flags"):
        render_mock_dictionary(
            tmp_path,
            ("  passive", f"  array Flags = [2] {element}\n\n  passive"),
            ("telemetry count: U8", "telemetry count: Flags"),
        )


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("telemetry gain:", "telemetry gains:"),
        ('gain: F32 format "{} rad"', 'gain: F64 format "{} rad"'),
        ('"{} rad"', '"{} deg"'),
        ("      enabled: bool", "      armed: bool"),
        ("    fast\n  }", "    fast\n    standby\n  }"),
    ],
    ids=["channel-renamed", "channel-retyped", "units", "parameter-renamed", "constant-added"],
)
def test_entries_differ_when_the_contract_does(tmp_path: Path, before: str, after: str) -> None:
    """Each change to a name, a type, a format or an enum shows in `entries`.

    Args:
        tmp_path: where the two models are written.
        before: the text the change replaces.
        after: what it becomes.
    """
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()

    changed = render_mock_dictionary(tmp_path / "b", (before, after))

    assert render_mock_dictionary(tmp_path / "a").entries("mock") != changed.entries("mock")


def test_entries_are_equal_when_only_ids_and_opcodes_differ(tmp_path: Path) -> None:
    """A channel ID and an opcode set by hand leave `entries` unchanged.

    Args:
        tmp_path: where the mock's model is written.
    """
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    moved = render_mock_dictionary(
        tmp_path / "b",
        ('format "{} rad"', 'id 0x20 format "{} rad"'),
        ("      count: U8\n    )", "      count: U8\n    ) opcode 5"),
    )
    original = render_mock_dictionary(tmp_path / "a")

    assert moved.channel("mock.gain").id != original.channel("mock.gain").id
    assert moved.entries("mock") == original.entries("mock")


_PARAMETERS = """    param get port prmGetOut
    param set port prmSetOut
    param limit: F32
    param mounting: Gnc.Matrix3
"""
"""Parameters given to the mock, with the ports a component with parameters needs."""


def test_each_parameter_is_listed_by_id_with_its_name(tmp_path: Path) -> None:
    """The mock's two parameters come by ID, named `mock.<parameter>`; their commands are marked.

    Instanced at base ID 0x2000, the two parameters are 0x2000 and 0x2001.

    Args:
        tmp_path: where the mock's model is written.
    """
    mock = render_mock_dictionary(tmp_path, ("    time get port", _PARAMETERS + "    time get port"), base_id=0x2000)

    named = {p.name: p for p in mock.parameters_by_id.values()}

    assert sorted(named) == ["mock.limit", "mock.mounting"]
    assert all(mock.parameters_by_id[p.id] is p for p in named.values())
    assert {name: p.id for name, p in named.items()} == {
        "mock.limit": 0x2000,
        "mock.mounting": 0x2001,
    }
    assert mock.command("mock.LIMIT_PRM_SET").kind == "set"
    assert mock.command("mock.LIMIT_PRM_SAVE").kind == "save"
    assert mock.command("mock.setMock").kind == "sync"


def test_a_parameter_of_a_type_not_coded_does_not_stop_the_dictionary_loading(tmp_path: Path) -> None:
    """A struct and a string parameter load, and the command that sets the struct refuses its arguments.

    Args:
        tmp_path: where the mock's model is written.
    """
    added = "    param pair: Pair\n    param label: string\n"
    mock = render_mock_dictionary(
        tmp_path,
        ("  passive", "  struct Pair { a: F64, b: F64 }\n\n  passive"),
        ("    time get port", _PARAMETERS + added + "    time get port"),
    )

    names = {p.name for p in mock.parameters_by_id.values()}

    assert {"mock.pair", "mock.label"} <= names
    with pytest.raises(
        ValueError, match=r"mock\.PAIR_PRM_SET has a parameter type the dictionary module does not code"
    ):
        mock.arguments("mock.PAIR_PRM_SET", {"val": {"a": 1.0, "b": 2.0}})


def test_every_gnc_instance_s_generated_dictionary_is_wise_fsw_s_entries_and_parameter_ids(
    fprime_configuration: str,
    dictionary: Dictionary,
    algorithm_instances: Callable[[str], tuple[Instance, ...]],
) -> None:
    """Each WiseFsw algorithm instance, in its configuration's generated dictionary, is WiseFsw's.

    The generated dictionary is the one the configuration's Python build flies; it states the
    instance's entries and parameter IDs as WiseFsw does.

    It also fails when an algorithm's `.fpp`, or a group it includes, changed and F´ was not
    rebuilt.

    Args:
        fprime_configuration: the configuration.
        dictionary: the dictionary the configuration's F´ build generated.
        algorithm_instances: gives a configuration's algorithm instances.
    """
    wise_fsw = dictionary
    instances = algorithm_instances(fprime_configuration)
    assert instances

    def ids(dictionary: Dictionary, instance: str) -> dict[str, int]:
        """Each of an instance's parameters' ID.

        Args:
            dictionary: a dictionary.
            instance: the instance's unqualified name.

        Returns:
            ID by `<instance>.<parameter>`.
        """
        named = dictionary.parameters_by_id.values()
        return {p.name: p.id for p in named if p.name.startswith(f"{instance}.")}

    for instance in instances:
        generated = Dictionary.from_sub_topology(instance.name.split(".", 1)[0])
        short = instance.name.rsplit(".", 1)[-1]
        expected = wise_fsw.entries(short)
        assert expected["channels"] or expected["commands"] or ids(wise_fsw, short), instance.name
        assert generated.entries(short) == expected, instance.name
        assert ids(generated, short) == ids(wise_fsw, short), instance.name


def test_no_command_text_is_larger_than_the_one_the_f_prime_configuration_reads_whole(dictionary: Dictionary) -> None:
    """Every command's text parameter holds at most what `PRM_LOAD_FILE`'s file name does.

    The deployment's configuration sets F´'s command string size to `FileNameStringSize`, the size of
    that file name; a text parameter declared larger would not be read whole.

    Args:
        dictionary: the dictionary the configuration's F´ build generated.
    """
    commands = json.loads(dictionary.path.read_text())["commands"]
    texts = {
        unqualified(command["name"]): {
            param["name"]: param["type"]["size"]
            for param in command["formalParams"]
            if param["type"].get("kind") == "string"
        }
        for command in commands
    }
    assert "fileName" in texts.get("prmDb.PRM_LOAD_FILE", {}), "PRM_LOAD_FILE's file name is a text parameter"
    limit = texts["prmDb.PRM_LOAD_FILE"]["fileName"]

    larger = [
        f"{name} parameter {param} holds {size} bytes, more than the {limit} the build reads"
        for name, params in texts.items()
        for param, size in params.items()
        if size > limit
    ]

    assert not larger, "; ".join(larger)


def test_a_configuration_s_dictionary_is_its_own_deployment_generated_once_per_content(
    configuration: str,
) -> None:
    """`from_sub_topology` names its deployment for the configuration and caches it per process.

    Args:
        configuration: the configuration.
    """
    generated = Dictionary.from_sub_topology(configuration)

    assert generated.metadata["deploymentName"] == f"Py{configuration}.Py{configuration}"
    assert Dictionary.from_sub_topology(configuration) is generated


def test_a_deployment_s_f_prime_struct_channels_load_into_uncoded(dictionary: Dictionary) -> None:
    """The subtopologies' struct channels are held by ID and name, apart from the coded channels.

    Args:
        dictionary: the configuration's real dictionary.
    """
    assert set(dictionary.uncoded.values()) == {f"version.CustomVersion{n:02d}" for n in range(1, 11)}, (
        "the framework's ten struct channels are the uncoded ones"
    )
    assert not set(dictionary.uncoded) & set(dictionary.channels_by_id), "an uncoded channel is not also coded"


class TestStringChannels:
    """A string channel is read by name, not through the coded channels."""

    @pytest.fixture(autouse=True)
    def _mock(self, mock_dictionary: Dictionary) -> None:
        """Holds the mock's dictionary.

        Args:
            mock_dictionary: the mock's dictionary, whose `note` is a string channel.
        """
        self.mock = mock_dictionary

    def test_a_string_channel_loads_into_strings_with_its_units(self) -> None:
        """`note` is one `StringChannel` of its ID, name and units, and no coded channel."""
        assert list(self.mock.strings) == ["mock.note"], "the mock's one string channel is `note`"
        assert tuple(self.mock.strings["mock.note"]) == (0x1006, "mock.note", "tag"), "`note` holds its ID and units"
        assert 0x1006 not in self.mock.channels_by_id, "a string channel is not a coded one"

    @pytest.mark.parametrize(
        ("name", "record", "units"),
        [
            ("mock.gain", lambda dictionary: dictionary.channel("mock.gain"), "rad"),
            ("mock.note", lambda dictionary: dictionary.strings["mock.note"], "tag"),
        ],
        ids=["channel", "string"],
    )
    def test_a_telemetry_channel_is_a_channel_s_or_a_string_channel_s(
        self, name: str, record: Callable[[Dictionary], Channel | StringChannel], units: str
    ) -> None:
        """`telemetry_channel` gives the coded channel or the string channel its name holds, with its units.

        Args:
            name: the channel.
            record: reads the channel's own record from the dictionary.
            units: the units its format gives.
        """
        found = self.mock.telemetry_channel(name)

        assert found == record(self.mock), f"{name} is the dictionary's own record of it"
        assert found.units == units, f"{name} has the units its format gives"

    def test_a_telemetry_channel_that_is_not_in_the_dictionary_is_refused_listing_both_kinds(self) -> None:
        """An unknown name raises `KeyError` naming it and listing the coded and the string channels."""
        with pytest.raises(KeyError) as refused:
            self.mock.telemetry_channel("mock.absent")

        message = str(refused.value)
        assert "mock.absent" in message, "the message names the missing channel"
        assert "mock.gain" in message, "the message lists the coded channels"
        assert "mock.note" in message, "the message lists the string channels"


@pytest.mark.parametrize(
    "build",
    [
        lambda tmp_path: (
            Dictionary(
                given := Path(shutil.copy(render_mock_dictionary(tmp_path / "source").path, tmp_path / "given.json"))
            ),
            given.resolve(),
        ),
        lambda tmp_path: (render_mock_dictionary(tmp_path / "mock"), None),
        lambda tmp_path: (Dictionary.from_sub_topology("MockFrame", contract=MOCK), None),
    ],
    ids=["read_from_a_path", "from_component", "from_sub_topology"],
)
def test_a_dictionary_holds_the_file_it_was_read_from_and_a_generated_one_s_file_lasts(
    tmp_path: Path,
    build: Callable[[Path], tuple[Dictionary, Path | None]],
) -> None:
    """`path` is a resolved file that parses as the dictionary JSON, and stays so after another is generated.

    Args:
        tmp_path: where the models and the given file are written.
        build: makes the dictionary under test, and the file it was read from when it was read from one.
    """
    (tmp_path / "source").mkdir()
    (tmp_path / "mock").mkdir()
    (tmp_path / "other").mkdir()
    dictionary, given = build(tmp_path)
    first = dictionary.path.read_text()

    render_mock_dictionary(tmp_path / "other", base_id=0x2000)

    assert given is None or dictionary.path == given, "a dictionary read from a file holds that file"
    assert dictionary.path == dictionary.path.resolve(), "the path is resolved"
    assert "metadata" in json.loads(dictionary.path.read_text()), "the file is the dictionary's JSON"
    assert dictionary.path.read_text() == first, "generating another dictionary leaves this one's file as it was"
