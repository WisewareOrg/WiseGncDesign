"""The `FswExtension` protocol `fsw_extension` emits declares the fixed functions of each built extension.

Needs each configuration's F´ build, skipped without it.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pytest

import lab
from fsw.codegen import fsw_extension
from fsw.codegen.deployment import REPOSITORY
from lab import power_cycle

if TYPE_CHECKING:
    from lab.fsw_extension import FswExtension

FIXED = {"boot", "receive_buffer", "step", "telemetry", "transmit_buffer", "uplink"}
"""The functions `lab/adapter.py` and `ground/fprime_station.py` call by name.

The `bus_*` and `cdh_*` pins are reached only by computed name.
"""


class Built(NamedTuple):
    """One configuration's extension, as loaded and as the emitter renders it.

    Attributes:
        copy: a loaded copy of the extension.
        source: the stub the emitter renders for it.
        protocol: the stub's `FswExtension` class.
    """

    copy: FswExtension
    source: str
    protocol: ast.ClassDef


def _protocol(source: str) -> ast.ClassDef:
    """The `FswExtension` class in a stub.

    Args:
        source: the stub's text.

    Returns:
        The class definition named `FswExtension`.
    """
    classes = [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "FswExtension"]
    assert len(classes) == 1, "the stub must define `FswExtension` exactly once"
    return classes[0]


def _methods(node: ast.ClassDef) -> list[ast.FunctionDef]:
    """A class's methods.

    Args:
        node: a class definition.

    Returns:
        The functions defined directly in it, in order.
    """
    return [n for n in node.body if isinstance(n, ast.FunctionDef)]


def _functions(copy: FswExtension) -> set[str]:
    """The extension's functions that are not `bus_*` or `cdh_*` contract pins.

    Args:
        copy: a loaded extension.

    Returns:
        Their names.
    """
    return {
        name
        for name in dir(copy)
        if not name.startswith("_") and callable(getattr(copy, name)) and not name.startswith(("bus_", "cdh_"))
    }


@pytest.fixture(scope="module")
def built(fprime_configuration: str) -> Iterator[Built]:
    """A configuration's extension, loaded, and its rendered stub, once; skips without its build.

    Args:
        fprime_configuration: the configuration.

    Yields:
        Built: the extension, its rendered stub and the stub's protocol class.
    """
    if not lab.built(fprime_configuration):
        pytest.skip(f"the F´ build of {fprime_configuration} is absent; run `just fsw`")
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(Path(__file__).parents[2])
        source = fsw_extension.render(f"lab._wise_fsw_{fprime_configuration}")
        yield Built(power_cycle.power_cycle(fprime_configuration), source, _protocol(source))


def test_the_protocol_s_methods_are_the_extension_s_functions(built: Built) -> None:
    """`FswExtension`'s method names equal the extension's function names that are not `bus_*` or `cdh_*`.

    Args:
        built: the configuration's extension and rendered stub.
    """
    methods = {m.name for m in _methods(built.protocol)}

    assert methods == _functions(built.copy), "the protocol's methods differ from the extension's functions"


def test_the_extension_has_exactly_the_fixed_functions(built: Built) -> None:
    """The extension's functions that are not `bus_*` or `cdh_*` are those the lab and ground call by name.

    Args:
        built: the configuration's extension and rendered stub.
    """
    functions = _functions(built.copy)

    assert functions == FIXED, f"the extension has {sorted(functions)}, the lab and ground call {sorted(FIXED)}"


def test_the_protocol_derives_from_protocol(built: Built) -> None:
    """`FswExtension` derives only from `Protocol`.

    Args:
        built: the configuration's extension and rendered stub.
    """
    assert [ast.unparse(base) for base in built.protocol.bases] == ["Protocol"]


def test_the_protocol_s_methods_take_self_first(built: Built) -> None:
    """Each of the protocol's methods has `self` as its first parameter, and there is at least one.

    Args:
        built: the configuration's extension and rendered stub.
    """
    methods = _methods(built.protocol)

    assert methods, "the protocol declares no method"
    assert [m.name for m in methods if not (m.args.args and m.args.args[0].arg == "self")] == []


def test_the_protocol_leaves_out_the_contract_pins(built: Built) -> None:
    """No protocol method is a `bus_*` or `cdh_*` contract pin.

    Args:
        built: the configuration's extension and rendered stub.
    """
    assert [m.name for m in _methods(built.protocol) if m.name.startswith(("bus_", "cdh_"))] == []


def test_the_stub_says_which_emitter_generated_it(built: Built) -> None:
    """The stub's first line is the header `# Generated by fsw.codegen.fsw_extension; never committed.`.

    Args:
        built: the configuration's extension and rendered stub.
    """
    assert built.source.splitlines()[0] == "# Generated by fsw.codegen.fsw_extension; never committed."


def test_main_writes_the_rendered_stub_beside_the_extension_it_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stub of a module `main` is given lands as `fsw_extension.pyi` in that module's directory.

    The extension is a mock module and `render` a mock, so no F´ build is needed.

    Args:
        tmp_path: holds the mock extension.
        monkeypatch: makes the module importable and replaces `render`.
    """
    (tmp_path / "mock_extension.py").write_text("")
    monkeypatch.syspath_prepend(tmp_path)
    monkeypatch.setattr(fsw_extension, "render", lambda module: f"the stub of {module}\n")

    fsw_extension.main(["mock_extension"])

    assert (tmp_path / "fsw_extension.pyi").read_text() == "the stub of mock_extension\n"


def test_an_extension_that_is_not_built_is_refused_naming_it_and_the_recipe() -> None:
    """`main` raises for a module that does not exist, naming it and `just fsw`."""
    with pytest.raises(ModuleNotFoundError, match=r"lab\._wise_fsw_Absent is not built; run `just fsw`"):
        fsw_extension.main(["lab._wise_fsw_Absent"])


def test_run_as_a_script_the_module_takes_the_extension_from_its_arguments() -> None:
    """`python -m fsw.codegen.fsw_extension <module>`, as CMake runs it, refuses an unbuilt one, naming it."""
    run = subprocess.run(
        [sys.executable, "-m", "fsw.codegen.fsw_extension", "lab._wise_fsw_Absent"],
        cwd=REPOSITORY,
        capture_output=True,
        text=True,
    )

    assert run.returncode != 0
    assert "lab._wise_fsw_Absent is not built; run `just fsw`" in run.stderr
