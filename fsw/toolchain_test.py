"""The toolchain pins in `mise.toml` and what holds them.

The compiler guard in `fsw/fprime/CMakeLists.txt` refuses in the two ways it can; configuring stops at the guard,
so no build and no pinned compiler is needed. The pin is varied through a scratch `mise.toml`, so those cases hold
whichever gcc the host has. The python pin, `.python-version`, must be the floor of `requires-python`.
"""

import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

import pytest

FSW = Path(__file__).parent
REPO = FSW.parent
FPRIME_FRAMEWORK = FSW / "fprime" / "lib" / "fprime"

needs_fprime = pytest.mark.skipif(not FPRIME_FRAMEWORK.is_dir(), reason="the F´ framework is not cloned")


@dataclass(frozen=True)
class Configured:
    """What one configure of the flight software measured.

    Attributes:
        returncode: the configure's exit status.
        output: its stdout and stderr, whitespace collapsed to single spaces.
    """

    returncode: int
    output: str


@needs_fprime
class TestCompilerGuard:
    """Configuring the flight software against a scratch `mise.toml`."""

    @pytest.fixture(autouse=True)
    def _setup(self, tmp_path: Path) -> None:
        """Keeps the test's scratch directory for the configure and the stubs.

        Args:
            tmp_path: the test's scratch directory.
        """
        self.tmp_path = tmp_path

    def pinned(self, name: str) -> Path:
        """The pinned install's compiler of a name, the one `mise.toml` pins.

        Args:
            name: the compiler's file name, `gcc` or `g++`.

        Returns:
            Its path in the conda:gxx install.
        """
        install = subprocess.run(["mise", "where", "conda:gxx"], capture_output=True, text=True, check=True)
        return Path(install.stdout.strip()) / "bin" / name

    def stub(self, name: str, real: Path, first_line: str) -> Path:
        """A compiler that runs a real one, but answers `--version` with a line of its own.

        Args:
            name: the stub's file name.
            real: the compiler it runs.
            first_line: what it prints for `--version`.

        Returns:
            The stub's path.
        """
        script = self.tmp_path / name
        script.write_text(
            f'#!/bin/sh\nif [ "$1" = "--version" ]; then echo "{first_line}"; exit 0; fi\nexec {real} "$@"\n'
        )
        script.chmod(0o755)
        return script

    def configure(self, mise_toml: str, *compilers: Path) -> Configured:
        """Configures the flight software against a project root holding only this `mise.toml`.

        Args:
            mise_toml: the scratch `mise.toml`'s text.
            *compilers: the C and C++ compilers to build with, the default ones when none.

        Returns:
            What the configure measured.
        """
        root = self.tmp_path / "root"
        root.mkdir()
        (root / "mise.toml").write_text(mise_toml)
        run = subprocess.run(
            [
                "cmake",
                "-S",
                str(FSW / "fprime"),
                "-B",
                str(self.tmp_path / "build"),
                f"-DFPRIME_PROJECT_ROOT={root}",
                f"-DFPRIME_FRAMEWORK_PATH={FPRIME_FRAMEWORK}",
                *(
                    f"-DCMAKE_{language}_COMPILER={path}"
                    for language, path in zip(("C", "CXX"), compilers, strict=False)
                ),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        return Configured(run.returncode, " ".join((run.stdout + run.stderr).split()))

    def test_a_pin_the_compiler_does_not_meet_is_refused(self) -> None:
        """A compiler whose version differs from the pin stops the configure, saying which gcc is pinned."""
        mise_toml = '[tools]\n"conda:gxx" = "0.0.1"\n'

        configured = self.configure(mise_toml)

        assert configured.returncode != 0, (
            f"the configure succeeded against a pin no compiler meets: {configured.output}"
        )
        assert "mise.toml pins gcc 0.0.1" in configured.output, f"the refusal did not name the pin: {configured.output}"
        assert "has no line of the form" not in configured.output, (
            f"a met-pin refusal read as an unreadable pin: {configured.output}"
        )

    @pytest.mark.parametrize("foreign_language", ["C", "C++"])
    def test_a_compiler_of_the_pinned_version_from_another_install_is_refused(self, foreign_language: str) -> None:
        """A compiler at the pin's version that is not conda-forge's stops the configure, printing its version line.

        Args:
            foreign_language: which compiler, C or C++, is the foreign one.
        """
        pinned_c, pinned_cxx = self.pinned("gcc"), self.pinned("g++")
        version = subprocess.run(
            [pinned_c, "-dumpfullversion"], capture_output=True, text=True, check=True
        ).stdout.strip()
        conda_line = subprocess.run(
            [pinned_c, "--version"], capture_output=True, text=True, check=True
        ).stdout.splitlines()[0]
        foreign_line = f"gcc (Ubuntu 15.2.0-4ubuntu1) {version}"
        c_line, cxx_line = (foreign_line, conda_line) if foreign_language == "C" else (conda_line, foreign_line)
        c = self.stub("cc", pinned_c, c_line)
        cxx = self.stub("c++", pinned_cxx, cxx_line)

        configured = self.configure(f'[tools]\n"conda:gxx" = "{version}"\n', c, cxx)

        assert configured.returncode != 0, (
            f"the configure succeeded with a foreign {foreign_language} compiler: {configured.output}"
        )
        assert f"mise.toml pins gcc {version}" in configured.output, (
            f"the refusal did not name the pin: {configured.output}"
        )
        assert foreign_line in configured.output, (
            f"the refusal did not print the foreign version line: {configured.output}"
        )

    @pytest.mark.parametrize(
        "mise_toml",
        [
            pytest.param('[tools]\n"conda:gcc" = "15.2.0"\n', id="key-renamed"),
            pytest.param('[tools]\npython = "3.12.16"\n', id="line-absent"),
            pytest.param('[tools]\n"conda:gxx" = "latest"\n', id="value-without-a-version"),
        ],
    )
    def test_a_pin_line_the_guard_cannot_read_is_refused_as_such(self, mise_toml: str) -> None:
        """A `mise.toml` with no readable pin stops the configure and blames the pin line, not the compiler.

        Args:
            mise_toml: the scratch `mise.toml`'s text.
        """
        configured = self.configure(mise_toml)

        assert configured.returncode != 0, f"the configure succeeded with no readable pin: {configured.output}"
        assert "mise.toml has no line of the form" in configured.output, (
            f"the refusal did not name the unreadable pin: {configured.output}"
        )
        assert "pins gcc" not in configured.output, (
            f"an unreadable pin was reported as a compiler mismatch: {configured.output}"
        )


def test_the_python_pin_is_the_floor_of_requires_python() -> None:
    """`.python-version` pins the Python that `requires-python` names as its lowest, so CI tests on the floor."""
    pin = (REPO / ".python-version").read_text().strip()
    requires = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["requires-python"]
    floor = re.fullmatch(r">=\s*(\d+\.\d+)(?:\.\d+)?", requires)
    assert floor, f"requires-python {requires!r} is not a plain `>=X.Y` floor"

    pinned_minor = ".".join(pin.split(".")[:2])

    assert pinned_minor == floor.group(1), (
        f".python-version pins python {pin}, but requires-python {requires!r} has its floor at {floor.group(1)}"
    )
