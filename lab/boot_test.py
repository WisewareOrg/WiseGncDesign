"""The pin's boot: PrmDb loads the case's parameter file, and a parameter left invalid fails it.

Skipped without the deployment `just fsw` builds.
"""

import itertools
import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple

import numpy as np
import pytest

from conftest import WiredCopy
from fsw.codegen.dictionary import Dictionary, Type
from ground import parameters
from ground.fprime_station import FprimeStation
from lab import dictionary_path

NS = 1_000_000_000
"""ns per s."""


def _id(dictionary: Dictionary, name: str) -> int:
    """A parameter's ID.

    Args:
        dictionary: the deployment's dictionary.
        name: `<instance>.<parameter>`.

    Returns:
        Its ID.
    """
    return next(i for i, p in dictionary.parameters_by_id.items() if p.name == name)


def _image(dat: Path, configuration: str, directory: Path) -> dict[str, Any]:
    """PrmDb's saved image, decoded by F´'s `fprime-prm-decode`, which is always given `-o`.

    Args:
        dat: the file PrmDb saved to.
        configuration: the copy's configuration, whose dictionary decodes it.
        directory: where the decoded image is written.

    Returns:
        Each instance's parameters by name, as the record holds them.
    """
    image = directory / "image.json"
    tool = Path(sys.executable).parent / "fprime-prm-decode"
    command = [tool, dat, "-d", dictionary_path(configuration), "-o", image]
    subprocess.run(command, check=True, capture_output=True)
    return json.loads(image.read_text())


def test_a_case_s_file_boots_every_parameter_valid(
    booted: ModuleType,
    dictionary: Dictionary,
    prm_record: Path,
) -> None:
    """The case's record holds every parameter of the deployment, and the copy boots on it.

    Args:
        booted: the test's copy of the deployment, which boots on the record or fails.
        dictionary: the copy's dictionary.
        prm_record: the case's parameter record.
    """
    recorded = {
        f"{instance.rsplit('.', 1)[1]}.{name}"
        for instance, values in json.loads(prm_record.read_text()).items()
        for name in values
    }
    assert recorded == {p.name for p in dictionary.parameters_by_id.values()}


def test_a_missing_file_fails_the_boot(fsw: ModuleType, tmp_path: Path, parameter_ids: list[int]) -> None:
    """No file at the path leaves every parameter invalid, each named.

    Args:
        fsw: the test's copy.
        tmp_path: the case's directory.
        parameter_ids: every parameter's ID, which boot holds valid.
    """
    missing = tmp_path / "run_0000.prm.dat"
    named = ", ".join(map(str, parameter_ids))

    with pytest.raises(RuntimeError, match=f"parameters {named} are not valid"):
        fsw.boot(str(missing), parameter_ids)


def test_a_parameter_missing_from_the_record_fails_the_boot(
    fsw: ModuleType,
    configuration: str,
    dictionary: Dictionary,
    prm_record: Path,
    parameter_ids: list[int],
) -> None:
    """A record without one parameter makes a `.dat` without it; boot names that parameter alone.

    Args:
        fsw: the test's copy.
        configuration: the copy's configuration.
        dictionary: the copy's dictionary.
        prm_record: the case's parameter record, edited here.
        parameter_ids: every parameter's ID, which boot holds valid.
    """
    entries = json.loads(prm_record.read_text())
    instance, values = next(iter(entries.items()))
    parameter = next(iter(values))
    del values[parameter]
    prm_record.write_text(json.dumps(entries))
    dropped = _id(dictionary, f"{instance.rsplit('.', 1)[1]}.{parameter}")

    with pytest.raises(RuntimeError, match=rf"^parameters {dropped} are not valid"):
        fsw.boot(str(parameters.dat(prm_record, dictionary_path(configuration))), parameter_ids)


def _changed(value: object, counter: Iterator[int]) -> object:
    """A record's value with each of its numbers raised by the next count, so no two are equal.

    Args:
        value: a parameter's value as the record holds it, a number or nested lists of numbers.
        counter: the counts, each used once.

    Returns:
        The changed value, of the same shape.
    """
    if isinstance(value, list):
        return [_changed(v, counter) for v in value]
    assert isinstance(value, int | float), "a parameter's value is a number or nested lists of numbers"
    return value + next(counter)


def test_prm_db_s_saved_image_decodes_to_the_edited_record(
    fsw: ModuleType,
    configuration: str,
    station: FprimeStation,
    tmp_path: Path,
    prm_record: Path,
    parameter_ids: list[int],
    bus: list[tuple[int, bytes]],
    wire: Callable[..., Callable[..., int]],
) -> None:
    """Every value edited in the record is the one PrmDb holds, read back from its own image.

    The `.dat` is removed once booted, so the file decoded is the one `PRM_SAVE_FILE` writes.

    Args:
        fsw: the test's copy.
        configuration: the copy's configuration.
        station: the station on it.
        tmp_path: where PrmDb's image is decoded.
        prm_record: the case's parameter record, edited here.
        parameter_ids: every parameter's ID, which boot holds valid.
        bus: every role's bus message on its LabBusDriver port.
        wire: wires the copy to the bus.
    """
    entries = json.loads(prm_record.read_text())
    counter = itertools.count(1)
    edited = {
        instance: {name: _changed(value, counter) for name, value in values.items()}
        for instance, values in entries.items()
    }
    assert edited != entries
    prm_record.write_text(json.dumps(edited))
    dat = parameters.dat(prm_record, dictionary_path(configuration))
    fsw.boot(str(dat), parameter_ids)
    dat.unlink()

    station.uplink("prmDb.PRM_SAVE_FILE", {}, 1)
    wire(fsw, configuration, bus)(NS)

    assert station.responses() == [(1, "OK", None)]
    assert _image(dat, configuration, tmp_path) == edited


class ParameterSet(NamedTuple):
    """The F64 parameter to set, and the values it is set to, as multiples of F64's greatest.

    Attributes:
        label: the row's name.
        array: whether the parameter is an array of F64, rather than one F64.
        span: the first and last element's multiple of F64's greatest, the elements between evenly spaced.
    """

    label: str
    array: bool
    span: tuple[float, float]


F64_MAX = float(np.finfo(np.float64).max)
"""The greatest F64."""

PARAMETER_SETS = [
    ParameterSet("scalar-least", False, (-1.0, -1.0)),
    ParameterSet("scalar-greatest", False, (1.0, 1.0)),
    ParameterSet("array", True, (-1.0, 1.0)),
]
"""A scalar F64 parameter at its least and its greatest, and an F64 array's distinct elements from least to greatest."""


def _settable(dictionary: Dictionary, array: bool) -> tuple[str, str, str, tuple[int, ...]] | None:
    """The first F64 parameter, by name, that a set command takes, scalar or array.

    Args:
        dictionary: the deployment's dictionary.
        array: whether to find one that takes an array of two or more elements.

    Returns:
        The set command's name, its save command's name, the parameter's name as `<instance>.<parameter>`
        and its shape; `None` when the deployment has none.
    """
    for parameter in sorted(dictionary.parameters_by_id.values(), key=lambda p: p.name):
        instance = parameter.name.split(".")[0]
        for command in dictionary.commands(instance):
            if command.kind != "set" or command.name.removesuffix("_PRM_SET").upper() != parameter.name.upper():
                continue
            ftype = command.types[0] if command.types else None
            if not isinstance(ftype, Type):
                continue
            dtype = ftype.dtype
            elements = int(np.prod(dtype.shape, dtype=int))
            if dtype.base == np.dtype(">f8") and (elements >= 2 if array else elements == 1 and not dtype.shape):
                return command.name, command.name.replace("_SET", "_SAVE"), parameter.name, dtype.shape
    return None


@pytest.mark.parametrize(
    "path", ["", "run_0000.prm.dat", "/run_0000.prm.dat"], ids=["empty", "relative", "in-the-root"]
)
def test_a_relative_path_or_one_in_the_root_is_refused(fsw: ModuleType, path: str, parameter_ids: list[int]) -> None:
    """The sandbox is the file's directory, which is never the root, so none of these paths boots.

    An empty path is the path's singular input: no other row catches an implementation that lets it through. It is
    refused with the others, being no absolute path, as `std::filesystem` and `pathlib` both count it relative.

    Args:
        fsw: the test's copy.
        path: the parameter file's path.
        parameter_ids: every parameter's ID, which boot holds valid.
    """
    with pytest.raises(ValueError, match="not an absolute path in a directory below the root"):
        fsw.boot(path, parameter_ids)


def _of_length(directory: Path, length: int, fill: str) -> Path:
    """A path in `directory` of exactly `length` characters, its last name made of `fill`.

    Args:
        directory: where the path ends.
        length: its length in characters.
        fill: the character its last name repeats.

    Returns:
        The path.
    """
    path = directory / (fill * (length - len(str(directory)) - 1))
    assert len(str(path)) == length, f"{directory} is too long to make a {length}-character path"
    return path


@pytest.mark.parametrize(("past", "boots"), [(0, True), (1, False)])
def test_a_file_s_path_longer_than_f_prime_s_file_names_is_refused_before_loading(
    fsw: ModuleType,
    tmp_path: Path,
    prm: str,
    parameter_ids: list[int],
    dictionary_constants: dict[str, int],
    past: int,
    boots: bool,
) -> None:
    """F´'s `FileNameStringSize` less its terminator is the longest path; a longer one is refused.

    Args:
        fsw: the test's copy.
        tmp_path: where the path is made.
        prm: the case's parameter file, copied to the path.
        parameter_ids: every parameter's ID, which boot holds valid.
        dictionary_constants: the dictionary's constants, which include `FileNameStringSize`.
        past: how many bytes the path runs past the longest F´ holds.
        boots: whether the copy boots on it.
    """
    longest = dictionary_constants["FileNameStringSize"] - 1
    path = _of_length(tmp_path, longest + past, "x")
    shutil.copyfile(prm, path)

    if boots:
        fsw.boot(str(path), parameter_ids)
    else:
        refusal = f" is {longest + past} bytes, past F´'s limit of {longest} "
        with pytest.raises(ValueError, match=refusal):
            fsw.boot(str(path), parameter_ids)


class TestPrmDbOnABootedCopy:
    """What F´'s parameter database holds and opens, on a copy booted on the case's parameters."""

    @pytest.fixture(autouse=True)
    def _wired(self, wired_copy: WiredCopy, dictionary: Dictionary, prm: str, prm_record: Path, tmp_path: Path) -> None:
        """Holds the wired copy, its station and step, the dictionary, and the case's files.

        Args:
            wired_copy: the test's copy, booted on `prm` and wired to the bus, with its station.
            dictionary: the copy's dictionary.
            prm: the case's parameter file, which the copy booted.
            prm_record: the case's parameter record, which every parameter holds.
            tmp_path: where PrmDb's image is decoded.
        """
        self.copy = wired_copy
        self.station = wired_copy.station
        self.step = wired_copy.step
        self.dictionary = dictionary
        self.prm = prm
        self.record = prm_record
        self.directory = tmp_path

    def _record_with(self, name: str, value: np.ndarray) -> dict[str, Any]:
        """The case's record with one parameter changed.

        Args:
            name: the parameter, `<instance>.<parameter>`.
            value: its new value.

        Returns:
            Each instance's parameters by name, as the record holds them.
        """
        instance, parameter = name.split(".")
        record = json.loads(self.record.read_text())
        [owner] = [key for key in record if key.rsplit(".", 1)[1] == instance]
        [recorded] = [key for key in record[owner] if key.upper() == parameter.upper()]
        record[owner][recorded] = value.tolist()
        return record

    @pytest.mark.parametrize("row", PARAMETER_SETS, ids=[row.label for row in PARAMETER_SETS])
    def test_f_prime_stores_each_f64_value_scalar_or_array_as_set(self, row: ParameterSet) -> None:
        """A parameter set to a value, then saved, is PrmDb's holding that value, each element of an array as sent.

        The `.dat` is removed once booted, so the file decoded is the one `PRM_SAVE_FILE` writes. A
        deployment with no F64 parameter of the row's kind skips it.

        Args:
            row: the parameter set.
        """
        found = _settable(self.dictionary, row.array)
        if found is None:
            pytest.skip(f"{self.copy.configuration} has no F64 {'array' if row.array else 'scalar'} parameter to set")
        set_command, save_command, name, shape = found
        value = (F64_MAX * np.linspace(*row.span, int(np.prod(shape, dtype=int)))).reshape(shape)
        expected = self._record_with(name, value)
        dat = Path(self.prm)
        dat.unlink()

        self.station.uplink(set_command, {"val": value}, 1)
        self.step(NS)
        self.station.uplink(save_command, {}, 2)
        self.step(2 * NS)
        self.station.uplink("prmDb.PRM_SAVE_FILE", {}, 3)
        self.step(3 * NS)

        assert self.station.responses() == [(1, "OK", None), (2, "OK", None), (3, "OK", None)], (
            "each command is answered OK"
        )
        assert _image(dat, self.copy.configuration, self.directory) == expected, (
            "the saved image holds each value as set"
        )

    @pytest.mark.parametrize(
        ("length", "response", "event"),
        [(239, "OK", "prmDb.PrmFileLoadComplete"), (240, "EXECUTION_ERROR", "prmDb.PrmFileReadError")],
        ids=["longest-opened", "type-longest"],
    )
    def test_f_prime_reads_a_command_s_text_whole_at_239_and_240_bytes(
        self, length: int, response: str, event: str
    ) -> None:
        """A file name of 239 bytes arrives equal and is opened; one of 240 arrives whole and is not.

        F´ opens no name of 240 bytes (`FileNameStringSize`, its terminator included), so that PrmDb answers
        `EXECUTION_ERROR` with `PrmFileReadError`, rather than `FORMAT_ERROR`, shows the text arrived whole.

        Args:
            length: the file name's length in bytes.
            response: the response PrmDb gives.
            event: the event PrmDb raises.
        """
        path = _of_length(Path(self.prm).parent, length, "x")
        shutil.copyfile(self.prm, path)

        self.station.uplink("prmDb.PRM_LOAD_FILE", {"fileName": str(path), "merge": "MERGE"}, 1)
        self.step(NS)

        assert self.station.responses() == [(1, response, None)], "PrmDb answers as the row says"
        raised = {record.name for record in self.station.events([self.station.telemetry()])}
        assert event in raised, "PrmDb raises the row's event"


def test_the_sandbox_is_the_case_s_directory(
    fsw: ModuleType,
    station: FprimeStation,
    tmp_path: Path,
    prm: str,
    parameter_ids: list[int],
    monkeypatch: pytest.MonkeyPatch,
    configuration: str,
    bus: list[tuple[int, bytes]],
    wire: Callable[..., Callable[..., int]],
) -> None:
    """PrmDb saves to the case's file and loads one beside it, but none from another directory.

    Each command is uplinked and stepped alone, so no step holds more than one command's events.

    Args:
        fsw: the test's copy.
        station: the station on it.
        tmp_path: the test's directory, holding the case's directory `case` and `elsewhere`.
        prm: the case's parameter file, in `case`.
        parameter_ids: every parameter's ID, which boot holds valid.
        monkeypatch: sets the working directory, which the loaded paths are relative to.
        configuration: the copy's configuration.
        bus: every role's bus message on its LabBusDriver port.
        wire: wires the copy to the bus.
    """
    monkeypatch.chdir(tmp_path)
    dat = Path(prm)
    case, elsewhere = dat.parent, tmp_path / "elsewhere"
    assert case == tmp_path / "case"
    elsewhere.mkdir()
    shutil.copyfile(dat, case / "beside.dat")
    shutil.copyfile(dat, elsewhere / "outside.dat")
    fsw.boot(prm, parameter_ids)
    dat.unlink()

    step = wire(fsw, configuration, bus)
    station.uplink("prmDb.PRM_SAVE_FILE", {}, 1)
    step(NS)
    station.uplink("prmDb.PRM_LOAD_FILE", {"fileName": "elsewhere/outside.dat", "merge": "MERGE"}, 2)
    step(2 * NS)
    station.uplink("prmDb.PRM_LOAD_FILE", {"fileName": "case/beside.dat", "merge": "MERGE"}, 3)
    step(3 * NS)

    assert station.responses() == [(1, "OK", None), (2, "EXECUTION_ERROR", None), (3, "OK", None)]
    assert dat.exists()
