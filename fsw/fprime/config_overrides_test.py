"""The F´ configuration override is F´'s own file at the pinned tag, changed in its one constant.

F´ overrides a configuration file by name, so the override is the whole of the pinned tag's file. It
may differ from it only in the line of the constant it changes, and in the `#` comment lines directly
above that line. A bump of the pinned tag that changes the file fails this until the override is
copied again. Skipped without the F´ clone `just _sync` fetches.
"""

from itertools import zip_longest

import pytest

from fsw.codegen.deployment import CLONE, REPOSITORY

CONSTANT = "FW_CMD_STRING_MAX_SIZE"
"""The one constant the override changes."""

PINNED = CLONE / "default" / "config" / "FpConstants.fpp"
"""The file the override copies, at the pinned tag."""

OVERRIDE = REPOSITORY / "fsw" / "fprime" / "config-overrides" / "FpConstants.fpp"
"""The override."""


def _without_the_constant(lines: list[str]) -> list[str]:
    """A file's lines without the constant's line and the `#` comment lines directly above it.

    Args:
        lines: the file's lines.

    Returns:
        The other lines, in order.

    Raises:
        AssertionError: when the file declares the constant other than once.
    """
    declared = [n for n, line in enumerate(lines) if line.startswith(f"constant {CONSTANT} ")]
    assert len(declared) == 1, f"{CONSTANT} is declared {len(declared)} times, not once"
    first = declared[0]
    while first > 0 and lines[first - 1].startswith("#"):
        first -= 1
    return lines[:first] + lines[declared[0] + 1 :]


def test_the_override_differs_from_the_pinned_file_only_in_its_one_constant():
    """Every line but the constant's, and the `#` comments directly above it, is F´'s at the pinned tag."""
    if not CLONE.exists():
        pytest.skip("the F´ clone is absent; run `just _sync`")
    assert PINNED.exists(), f"the pinned file {PINNED} is absent from the F´ clone"
    assert OVERRIDE.exists(), f"the override {OVERRIDE} is absent"
    pinned = _without_the_constant(PINNED.read_text().splitlines())
    override = _without_the_constant(OVERRIDE.read_text().splitlines())

    for own, kept in zip_longest(override, pinned):
        assert own == kept, f"the override has {own!r} where F´'s file has {kept!r}"
