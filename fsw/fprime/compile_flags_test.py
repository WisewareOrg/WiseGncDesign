"""Each C++ source of the F´ build is compiled with the flags of its kind (docs/development-plan.md).

The C++ written here, with our generators' output, carries the stricter warnings and the flight rules'
`-fno-exceptions -fno-rtti`; F´'s framework and its `*Ac.cpp` carry the stricter warnings never; the
pins and the pybind modules, test equipment, compile with exceptions. Read from the commands ninja
runs, so a source a new generator adds is held to them. Skipped without the build `just fsw` makes.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

FPRIME = Path(__file__).resolve().parent
"""The F´ project: the build's parent."""

BUILD = FPRIME / "build-fprime-automatic-native"
"""Where `just fsw` builds."""

STRICT = {"-Wfloat-equal", "-Wvla", "-Wduplicated-cond", "-Wduplicated-branches", "-Wlogical-op"}
"""The warnings the C++ written here is held to beyond F´'s set."""

F_PRIME_FRAMEWORK = (FPRIME / "lib" / "fprime", BUILD / "F-Prime", BUILD / "versions")
"""Where F´'s own sources are, and the sources F´ generates into the build."""

TEST_EQUIPMENT_SUFFIXES = ("Pins.cpp", "Module.cpp")
"""The names of the pins' and the pybind modules' sources, which may throw."""


def classify(source: Path) -> str:
    """Which kind of source a file is.

    Args:
        source: the source file.

    Returns:
        `framework` for F´'s own and its `*Ac.cpp`, `equipment` for the pins and pybind modules,
        else `flight`: the C++ written here or generated for it.
    """
    if source.name.endswith("Ac.cpp") or any(source.is_relative_to(root) for root in F_PRIME_FRAMEWORK):
        return "framework"
    return "equipment" if source.name.endswith(TEST_EQUIPMENT_SUFFIXES) else "flight"


def violations(commands: list[dict[str, str]]) -> list[str]:
    """What the compile commands get wrong for their sources' kinds.

    Args:
        commands: ninja's compilation database entries: each `file` and `command`.

    Returns:
        One sentence for each source and each way it is compiled wrongly.
    """
    wrong = []
    for entry in commands:
        flags = entry["command"].split()
        source = Path(entry["file"])
        kind = classify(source)
        exceptions = [flag for flag in flags if flag in ("-fexceptions", "-fno-exceptions")]
        if kind == "framework":
            wrong += [f"{source} is F´'s and takes {flag}" for flag in sorted(STRICT & set(flags))]
            continue
        wrong += [f"{source} lacks {flag}" for flag in sorted(STRICT - set(flags))]
        wanted = "-fexceptions" if kind == "equipment" else "-fno-exceptions"
        if not exceptions or exceptions[-1] != wanted:
            wrong.append(f"{source} is {kind} and does not end on {wanted}")
        if kind == "flight" and "-fno-rtti" not in flags:
            wrong.append(f"{source} is flight and lacks -fno-rtti")
    return wrong


def _flight(*flags: str, name: str = "Flight.cpp") -> dict[str, str]:
    """A compile command of a source written here.

    Args:
        *flags: its flags.
        name: its file.

    Returns:
        A database entry.
    """
    return {"file": str(FPRIME.parent.parent / "algorithms" / name), "command": "g++ " + " ".join(flags) + " -c"}


GOOD = (*sorted(STRICT), "-fno-exceptions", "-fno-rtti")


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        pytest.param(_flight(*GOOD), [], id="flight_with_all"),
        pytest.param(_flight(*GOOD[1:]), ["-Wduplicated-branches"], id="flight_lacking_a_warning"),
        pytest.param(
            _flight(*GOOD, "-fexceptions"), ["does not end on -fno-exceptions"], id="flight_with_later_exceptions"
        ),
        pytest.param(_flight(*GOOD[:-1]), ["lacks -fno-rtti"], id="flight_with_rtti"),
        pytest.param(_flight(*GOOD, "-fexceptions", name="ThingPins.cpp"), [], id="pins_with_exceptions"),
        pytest.param(
            _flight(*GOOD, name="ThingPins.cpp"), ["does not end on -fexceptions"], id="pins_without_exceptions"
        ),
        pytest.param(
            {"file": str(FPRIME / "lib" / "fprime" / "Fw" / "A.cpp"), "command": "g++ -fno-exceptions -fno-rtti -c"},
            [],
            id="framework_without_the_warnings",
        ),
        pytest.param(
            {"file": str(BUILD / "Svc" / "BAc.cpp"), "command": "g++ -Wvla -fno-exceptions -fno-rtti -c"},
            ["takes -Wvla"],
            id="ac_with_a_warning",
        ),
        pytest.param(
            {"file": str(BUILD / "F-Prime" / "Svc" / "Cfg.cpp"), "command": "g++ -fno-exceptions -fno-rtti -c"},
            [],
            id="framework_generated_into_the_build",
        ),
        pytest.param(
            {"file": str(BUILD / "fsw" / "NewGeneratorOutput.cpp"), "command": "g++ -fno-exceptions -fno-rtti -c"},
            ["lacks -Wduplicated-branches", "lacks -Wduplicated-cond"],
            id="a_new_generator_s_output_is_held_as_ours",
        ),
    ],
)
def test_violations_names_each_way_a_source_is_compiled_wrongly(entry: dict[str, str], expected: list[str]):
    """The checker flags each wrong compile command, and passes each right one.

    Args:
        entry: a compilation database entry.
        expected: fragments of the sentences it gives, none for a right one.
    """
    found = violations([entry])

    assert len(found) >= len(expected), f"{found} lack {expected}"
    assert all(any(fragment in sentence for sentence in found) for fragment in expected), f"{found} lack {expected}"
    assert bool(found) == bool(expected), f"{entry}: {found}"


def test_every_source_of_the_build_is_compiled_with_the_flags_of_its_kind():
    """No source of the F´ build is compiled with another kind's flags."""
    ninja = Path(sys.executable).parent / "ninja"
    if not (BUILD / "build.ninja").exists() or not ninja.exists():
        pytest.skip("the F´ build is absent; run `just fsw`")
    database = json.loads(
        subprocess.run([ninja, "-C", BUILD, "-t", "compdb"], check=True, capture_output=True, text=True).stdout
    )
    compiles = [e for e in database if e["file"].endswith(".cpp") and " -c " in f"{e['command']} "]

    wrong = violations(compiles)

    assert compiles, "ninja lists no C++ compile command"
    assert wrong == [], f"{len(wrong)} sources are compiled with the wrong flags: {wrong}"
