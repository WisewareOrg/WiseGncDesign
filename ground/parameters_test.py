"""The ground's parameter record of a case, and the `.dat` F´'s own tool makes from it.

The parameters are every algorithm component's, generated from the contract, and the `.dat` is
made against each configuration's dictionary.
"""

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import pytest
from fprime_gds.common.loaders.prm_json_loader import PrmJsonLoader

from fsw.codegen.dictionary import Dictionary
from fsw.codegen.fpp_model import Instance
from ground import parameters
from lab import dictionary_path


def _entry(tuple_: NamedTuple) -> dict[str, Any]:
    """A parameters tuple as the record holds it: each field by name, an array as nested lists.

    Args:
        tuple_: the tuple.

    Returns:
        The entry.
    """
    return {name: np.asarray(value).tolist() for name, value in tuple_._asdict().items()}


def _configuration_s(algorithm_parameters: dict[str, Any], instances: tuple[Instance, ...]) -> dict[str, Any]:
    """The tuples of a configuration's algorithm instances.

    Args:
        algorithm_parameters: each algorithm component's tuple.
        instances: the configuration's algorithm instances.

    Returns:
        Each instance's tuple, by its qualified name.
    """
    return {i.name: algorithm_parameters[i.component] for i in instances}


def test_the_record_holds_every_field_under_the_instance_it_is_keyed_by(
    tmp_path: Path, algorithm_parameters: dict[str, Any]
) -> None:
    """Each tuple is written under its key, a qualified instance, each value as JSON numbers.

    Args:
        tmp_path: where the case's files are written.
        algorithm_parameters: each algorithm component's tuple.
    """
    tuples = {f"MockConfiguration.mock{n}": tuple_ for n, tuple_ in enumerate(algorithm_parameters.values())}
    assert tuples

    record = parameters.write(tuples, tmp_path / "run_0000.prm.json")

    assert record == tmp_path / "run_0000.prm.json"
    assert json.loads(record.read_text()) == {instance: _entry(tuple_) for instance, tuple_ in tuples.items()}


def test_f_prime_s_tool_makes_the_dat_beside_the_record_and_decodes_it_back(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    fprime_configuration: str,
    dictionary: Dictionary,
    algorithm_instances: Callable[[str], tuple[Instance, ...]],
    algorithm_parameters: dict[str, Any],
) -> None:
    """The `.dat` decodes, with `-o` so the record is never overwritten, to the record's values.

    Making it prints nothing, so a campaign's output carries no line per case.

    Args:
        tmp_path: where the case's files are written.
        capsys: captures what making the `.dat` prints.
        fprime_configuration: the configuration, whose dictionary the `.dat` is made against.
        dictionary: that dictionary, whose absence skips the test.
        algorithm_instances: gives a configuration's algorithm instances.
        algorithm_parameters: each algorithm component's tuple.
    """
    tuples = _configuration_s(algorithm_parameters, algorithm_instances(fprime_configuration))
    record = parameters.write(tuples, tmp_path / "run_0000.prm.json")
    written = record.read_text()

    dat = parameters.dat(record, dictionary_path(fprime_configuration))

    assert capsys.readouterr().out == ""
    assert dat == tmp_path / "run_0000.prm.dat"
    decoded = tmp_path / "decoded.json"
    tool = Path(sys.executable).parent / "fprime-prm-decode"
    command = [tool, dat, "-d", dictionary_path(fprime_configuration), "-o", decoded]
    subprocess.run(command, check=True, capture_output=True)
    assert json.loads(decoded.read_text()) == json.loads(written)
    assert record.read_text() == written


def test_dats_made_against_one_dictionary_parse_it_once_and_each_decodes_to_its_own_record(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fprime_configuration: str,
    dictionary: Dictionary,
    algorithm_instances: Callable[[str], tuple[Instance, ...]],
    algorithm_parameters: dict[str, Any],
    case_parameters: dict[str, Any],
) -> None:
    """A dictionary is read once however many cases are made against it, and no case reads another's values.

    The two records differ in every value, so a `.dat` served from another case's parse decodes to
    the wrong record. The dictionary is a copy, so no earlier parse of it in the process counts.

    Args:
        tmp_path: where the cases' files and the dictionary copy are written.
        monkeypatch: patches F´'s dictionary loader with one that counts.
        fprime_configuration: the configuration, whose dictionary the `.dat`s are made against.
        dictionary: that dictionary, whose absence skips the test.
        algorithm_instances: gives a configuration's algorithm instances.
        algorithm_parameters: each algorithm component's tuple.
        case_parameters: each algorithm instance's tuple, every value zero.
    """
    copy = Path(shutil.copy(dictionary_path(fprime_configuration), tmp_path / "dictionary.json"))
    parses = []
    construct_dicts = PrmJsonLoader.construct_dicts

    def counting(self: PrmJsonLoader, *args: object) -> object:
        """F´'s parse of a dictionary, recorded and passed through.

        Args:
            self: the loader.
            *args: the dictionary's path.

        Returns:
            What F´'s parse returns.
        """
        parses.append(args)
        return construct_dicts(self, *args)

    monkeypatch.setattr(PrmJsonLoader, "construct_dicts", counting)
    cases = {
        "first": _configuration_s(algorithm_parameters, algorithm_instances(fprime_configuration)),
        "second": case_parameters,
    }
    tool = Path(sys.executable).parent / "fprime-prm-decode"

    for name, tuples in cases.items():
        record = parameters.write(tuples, tmp_path / f"{name}.prm.json")
        dat = parameters.dat(record, copy)
        decoded = tmp_path / f"{name}.decoded.json"
        subprocess.run([tool, dat, "-d", copy, "-o", decoded], check=True, capture_output=True)
        assert json.loads(decoded.read_text()) == json.loads(record.read_text()), name

    assert len(parses) == 1


def test_a_dictionary_whose_content_changes_is_parsed_again(
    tmp_path: Path,
    fprime_configuration: str,
    dictionary: Dictionary,
    algorithm_instances: Callable[[str], tuple[Instance, ...]],
    algorithm_parameters: dict[str, Any],
) -> None:
    """A `.dat` made after a dictionary lost a parameter the record names is refused, never served from the old parse.

    Args:
        tmp_path: where the case's files and the dictionary copy are written.
        fprime_configuration: the configuration, whose dictionary is copied.
        dictionary: that dictionary, whose absence skips the test.
        algorithm_instances: gives a configuration's algorithm instances.
        algorithm_parameters: each algorithm component's tuple.
    """
    copy = tmp_path / "dictionary.json"
    shutil.copy(dictionary_path(fprime_configuration), copy)
    tuples = _configuration_s(algorithm_parameters, algorithm_instances(fprime_configuration))
    record = parameters.write(tuples, tmp_path / "run_0000.prm.json")
    parameters.dat(record, copy)
    content = json.loads(copy.read_text())
    dropped = content["parameters"].pop()
    assert dropped["name"].rpartition(".")[0] in tuples
    copy.write_text(json.dumps(content))

    with pytest.raises(RuntimeError, match="Unable to find param"):
        parameters.dat(record, copy)
