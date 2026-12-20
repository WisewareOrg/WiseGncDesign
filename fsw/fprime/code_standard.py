"""The code-standard gate: which sources are the flight C++, and the three checks the CI job runs on CodeQL's output.

Run as `python -m fsw.fprime.code_standard <check> <path>`, `<check>` one of `findings`, `plan` and `coverage`.
Each prints its failure lines and exits 1 if there are any. See `docs/development-plan.md` for the rules the
queries hold.
"""

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

FPRIME = Path(__file__).resolve().parent
"""The F´ project: the build's parent."""

REPO = FPRIME.parents[1]
"""The repository root, which CodeQL's result locations are relative to."""

BUILD = FPRIME / "build-fprime-automatic-native"
"""Where `just fsw` builds."""

NINJA = Path(sys.executable).parent / "ninja"
"""The ninja beside the interpreter."""

_NOT_WRITTEN_HERE = (FPRIME / "lib", BUILD / "F-Prime", BUILD / "versions", REPO / ".venv")
"""Where sources are that this repository does not write: F´'s clone, what F´ generates, the environment."""

_PLAN = REPO / "docs" / "development-plan.md"
_QUERY_ID = re.compile(r"`((?:cpp|c)/[^`\s]+)`")


def classify(source: Path) -> str:
    """Which kind of source a file is.

    Args:
        source: the source file.

    Returns:
        `framework` for what is not written here: F´'s own, its `*Ac` autocode, CMake's configure
        sources and the environment; `equipment` for the `*Pins` and `*Module` sources, which may throw;
        else `flight`: the C++ written here or generated for it.
    """
    if (
        source.stem.endswith("Ac")
        or "CMakeFiles" in source.parts
        or any(source.is_relative_to(root) for root in _NOT_WRITTEN_HERE)
    ):
        return "framework"
    return "equipment" if source.stem.endswith(("Pins", "Module")) else "flight"


def compiles() -> list[dict[str, str]]:
    """The C++ compile commands of the F´ build.

    Returns:
        The `.cpp` entries of ninja's compilation database whose command compiles (` -c `).
    """
    database = json.loads(
        subprocess.run([NINJA, "-C", BUILD, "-t", "compdb"], check=True, capture_output=True, text=True).stdout
    )
    return [e for e in database if e["file"].endswith(".cpp") and " -c " in f"{e['command']} "]


def findings(sarif: Path) -> list[str]:
    """The results that lie in a flight file.

    Args:
        sarif: CodeQL's SARIF output.

    Returns:
        One `<path>:<line> <ruleId>: <message>` line for each.
    """
    lines = []
    for run in json.loads(sarif.read_text())["runs"]:
        for result in run["results"]:
            physical = result["locations"][0]["physicalLocation"]
            path = REPO / physical["artifactLocation"]["uri"]
            if classify(path) == "flight":
                lines.append(
                    f"{path.relative_to(REPO)}:{physical['region']['startLine']} "
                    f"{result['ruleId']}: {result['message']['text']}"
                )
    return lines


def plan(sarif: Path) -> list[str]:
    """How the query ids the development plan names differ from the rules the run executed.

    Args:
        sarif: CodeQL's SARIF output.

    Returns:
        One line for each id on one side only.
    """
    planned = set(_QUERY_ID.findall(_PLAN.read_text()))
    executed = {rule["id"] for rule in json.loads(sarif.read_text())["runs"][0]["tool"]["driver"]["rules"]}
    return [f"{rule}: executed, not named by the plan" for rule in sorted(executed - planned)] + [
        f"{rule}: named by the plan, not executed" for rule in sorted(planned - executed)
    ]


def coverage(database: Path) -> list[str]:
    """The flight sources the build compiles that the CodeQL database lacks.

    Prints how many flight sources it checked.

    Args:
        database: the CodeQL database directory.

    Returns:
        One line for each missing source, and one if the build compiles no flight source.
    """
    with zipfile.ZipFile(database / "src.zip") as archive:
        extracted = set(archive.namelist())
    flight = [e["file"] for e in compiles() if classify(Path(e["file"])) == "flight"]
    missing = [file for file in flight if file.lstrip("/") not in extracted]
    if missing:
        print(f"{len(flight)} flight sources, {len(missing)} missing from the database")
        return [f"{file} is not in the database" for file in missing]
    print(f"{len(flight)} flight sources, each in the database")
    return [] if flight else ["no flight source compiled"]


if __name__ == "__main__":
    check, path = sys.argv[1:]
    failures = {"findings": findings, "plan": plan, "coverage": coverage}[check](Path(path))
    for line in failures:
        print(line)
    sys.exit(1 if failures else 0)
