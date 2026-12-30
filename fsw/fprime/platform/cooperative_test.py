"""Sim::Cooperative's queue bound: a queue past CAPACITY is refused, not written, and the next addTask asserts on it.

`Cooperative.hpp`. `registerQueue` runs from `initComponents`, before F´'s fatal route is connected, where a failing
`FW_ASSERT` returns in `Release`; `addTask` is the first call after it. Reached through `_cooperative`, built from
`fsw/fprime/testing/CooperativeModule.cpp`, whose hook records each F´ assert and returns, as that route does; skipped
without the extension `just fsw` builds.
"""

from pathlib import Path
from types import ModuleType

import pytest


@pytest.fixture(scope="module")
def cooperative_module() -> ModuleType:
    """The extension holding Sim::Cooperative; skips without its build.

    Returns:
        `_cooperative`.
    """
    try:
        from fsw.fprime.testing import _cooperative
    except ImportError:
        pytest.skip("the F´ build of `_cooperative` is absent; run `just fsw`")
    return _cooperative


class TestAQueuePastCapacity:
    """A fresh Sim::Cooperative holding CAPACITY queues, `q0` onward, then handed the queue `past`."""

    @pytest.fixture(autouse=True)
    def _full(self, cooperative_module: ModuleType) -> None:
        """Registers CAPACITY queues on a fresh Cooperative, none of them asserting.

        Args:
            cooperative_module: the extension.
        """
        self.capacity = cooperative_module.CAPACITY
        self.cooperative = cooperative_module.Cooperative()
        reported = {n: self.cooperative.register_queue(f"q{n}") for n in range(self.capacity)}
        asserting = {n: asserts for n, asserts in reported.items() if asserts}
        assert not asserting, f"registrations within CAPACITY ({self.capacity}) asserted: {asserting}"

    def test_it_is_refused_with_one_assert_from_cooperative(self) -> None:
        """The queue past CAPACITY reports exactly one assert, and it is Cooperative.cpp's.

        A second assert is `Fw::Array`'s subscript check: a write past the array, undefined behaviour once the assert
        returns. No assert at all is a write refused unreported, or not refused.
        """
        reported = self.cooperative.register_queue("past")

        assert len(reported) == 1, (
            f"the registration past CAPACITY ({self.capacity}) reported {len(reported)} asserts, not 1: {reported}"
        )
        assert Path(reported[0].file).name == "Cooperative.cpp", (
            f"the registration past CAPACITY asserted in {reported[0]}, not in Cooperative.cpp"
        )

    def test_the_next_add_task_asserts_on_the_refusal(self) -> None:
        """A task paired with a stored queue, added after the refusal, reports exactly one assert, Cooperative.cpp's.

        `q0`'s task, added before the refusal, reports none, so the pairing is valid and the refusal is the one
        reason left for `q1`'s to assert. A second assert is `Fw::Array`'s: the count left past CAPACITY.
        """
        before = self.cooperative.add_task("q0")
        assert not before, f"adding q0's task before any refusal asserted: {before}"
        refused = self.cooperative.register_queue("past")
        assert len(refused) == 1, f"the registration past CAPACITY reported {refused}, not one assert"

        reported = self.cooperative.add_task("q1")

        assert len(reported) == 1, f"addTask after a refused queue reported {len(reported)} asserts, not 1: {reported}"
        assert Path(reported[0].file).name == "Cooperative.cpp", (
            f"addTask after a refused queue asserted in {reported[0]}, not in Cooperative.cpp"
        )
