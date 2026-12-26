"""SimTask, the deployment's Os::Task with no thread, through F´'s task interface, `Os::TaskInterface`.

`SimTask.hpp`: it has no thread, so a suspend or a resume has nothing to act on, it has no handle, and a delay
returns at once. Reached through `_sim_task`, built from `fsw/fprime/testing/SimTaskModule.cpp`, in which an F´ assert
ends the process as the deployment's fatal route does; skipped without the extension `just fsw` builds.
"""

import time
from collections.abc import Callable
from types import ModuleType

import pytest


@pytest.fixture(scope="module")
def sim_task() -> ModuleType:
    """The extension holding SimTask; skips without its build.

    Returns:
        `_sim_task`.
    """
    try:
        from fsw.fprime.testing import _sim_task
    except ImportError:
        pytest.skip("the F´ build of `_sim_task` is absent; run `just fsw`")
    return _sim_task


class TestATaskWithNoThread:
    """A SimTask, never started: each call on a fresh one."""

    @pytest.mark.parametrize(
        "control",
        [
            lambda sim_task: sim_task.suspend(intentional=True),
            lambda sim_task: sim_task.suspend(intentional=False),
            lambda sim_task: sim_task.resume(),
        ],
        ids=["suspend-intentional", "suspend-unintentional", "resume"],
    )
    def test_a_suspend_or_resume_returns_without_asserting(
        self, sim_task: ModuleType, control: Callable[[ModuleType], object]
    ) -> None:
        """A suspend of either kind, and a resume, return without an F´ assert: no thread, nothing to act on.

        F´'s Posix task asserts on both calls. Here an assert reaches the module's hook, which aborts the worker, and
        pytest-xdist reports this row as failed ("worker crashed"). A return is the whole observable, so there is no
        assert. A call that blocks hangs the run.

        Args:
            sim_task: the extension.
            control: the call, given the extension.
        """
        control(sim_task)

    def test_it_reports_no_handle(self, sim_task: ModuleType) -> None:
        """`getHandle` gives no handle: a task with no thread has none.

        Args:
            sim_task: the extension.
        """
        handle = sim_task.has_handle()

        assert not handle, f"getHandle gave a handle (has_handle() is {handle!r})"


def test_a_delay_returns_ok_before_its_interval_has_elapsed(sim_task: ModuleType) -> None:
    """A delay of 10 s returns `OP_OK` before 10 s have passed: simulated time moves only on the tick.

    Args:
        sim_task: the extension.
    """
    interval_s = 10
    start = time.monotonic()

    status = sim_task.delay(interval_s, 0)

    elapsed = time.monotonic() - start
    assert status == sim_task.OP_OK, f"the delay returned status {status}, not OP_OK ({sim_task.OP_OK})"
    assert elapsed < interval_s, f"the delay took {elapsed:.3f} s of the {interval_s} s asked for"
