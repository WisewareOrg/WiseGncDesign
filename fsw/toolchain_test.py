"""The toolchain pins in `mise.toml` and what holds them.

The compiler guard in `fsw/fprime/CMakeLists.txt` refuses in the two ways it can; configuring stops at the guard,
so no build and no pinned compiler is needed. The pin is varied through a scratch `mise.toml`, so those cases hold
whichever gcc the host has. The python pin must be the floor of `requires-python`.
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
    """What one configure of the flight software measured."""

    returncode: int
    output: str


@needs_fprime
class TestCompilerGuard:
    """Configuring the flight software against a scratch `mise.toml`."""

    @pytest.fixture(autouse=True)
    def _setup(self, tmp_path):
        self.tmp_path = tmp_path

    def configure(self, mise_toml: str) -> Configured:
        """Configure the flight software against a project root holding only this `mise.toml`."""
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
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        return Configured(run.returncode, " ".join((run.stdout + run.stderr).split()))

    def test_a_pin_the_compiler_does_not_meet_is_refused(self):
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

    @pytest.mark.parametrize(
        "mise_toml",
        [
            pytest.param('[tools]\n"conda:gcc" = "15.2.0"\n', id="key-renamed"),
            pytest.param('[tools]\npython = "3.12.16"\n', id="line-absent"),
            pytest.param('[tools]\n"conda:gxx" = "latest"\n', id="value-without-a-version"),
        ],
    )
    def test_a_pin_line_the_guard_cannot_read_is_refused_as_such(self, mise_toml):
        """A `mise.toml` with no readable pin stops the configure and blames the pin line, not the compiler."""
        configured = self.configure(mise_toml)

        assert configured.returncode != 0, f"the configure succeeded with no readable pin: {configured.output}"
        assert "mise.toml has no line of the form" in configured.output, (
            f"the refusal did not name the unreadable pin: {configured.output}"
        )
        assert "pins gcc" not in configured.output, (
            f"an unreadable pin was reported as a compiler mismatch: {configured.output}"
        )


def test_the_python_pin_is_the_floor_of_requires_python():
    """`mise.toml` pins the Python that `requires-python` names as its lowest, so CI tests on the floor."""
    pin = tomllib.loads((REPO / "mise.toml").read_text())["tools"]["python"]
    requires = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["requires-python"]
    floor = re.fullmatch(r">=\s*(\d+\.\d+)(?:\.\d+)?", requires)
    assert floor, f"requires-python {requires!r} is not a plain `>=X.Y` floor"

    pinned_minor = ".".join(pin.split(".")[:2])

    assert pinned_minor == floor.group(1), (
        f"mise.toml pins python {pin}, but requires-python {requires!r} has its floor at {floor.group(1)}"
    )
