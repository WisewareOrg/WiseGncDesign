"""The scenarios `scenarios/leo.py` defines, run on a mock ground that records what the procedure asks of it.

TST001 and TST002 say each scenario boots in its orbit and runs for 5700 s; the procedure is what nav is
commanded to do from tracking, and when.
"""

from collections.abc import Callable, Coroutine
from typing import Any, cast

import numpy as np
import pytest

from ground.procedures import Ground
from scenarios.leo import initialize_nav_from_tracking, leo400, leo500

TRUTH = {"q_BN": np.array([1.0, 0.0, 0.0, 0.0]), "r_N": np.array([7.0e6, 0.0, 0.0]), "v_N": np.array([0.0, 7.5e3, 0.0])}
"""The vehicle's true state the mock ground tracks."""


class MockGround:
    """A ground whose waits advance a clock and whose calls are recorded, in order.

    Attributes:
        now_s: s, the clock.
        calls: each call made, as `(name, args, keywords)`.
        nav_state: what `tlm("nav.navState")` reads, per call, then the last.
    """

    now_s: float
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]]
    nav_state: list[str | None]

    def __init__(self, nav_state: list[str | None]) -> None:
        """Starts at t = 0 with no call made.

        Args:
            nav_state: the values `nav.navState` reads, in order, the last repeating.
        """
        self.now_s = 0.0
        self.calls = []
        self.nav_state = nav_state

    async def sleep(self, duration_s: float) -> None:
        """Advances the clock.

        Args:
            duration_s: s, the wait.
        """
        self.calls.append(("sleep", (duration_s,), {}))
        self.now_s += duration_s

    def truth(self) -> dict[str, np.ndarray]:
        """The tracked state.

        Returns:
            The state.
        """
        self.calls.append(("truth", (), {}))
        return TRUTH

    async def send(self, name: str, **args: object) -> None:
        """Records a command.

        Args:
            name: `<instance>.<command>`.
            **args: its arguments.
        """
        self.calls.append(("send", (name,), args))

    def tlm(self, name: str) -> object:
        """The next value of `nav.navState`.

        Args:
            name: the channel.

        Returns:
            The value.
        """
        assert name == "nav.navState"
        return self.nav_state.pop(0) if len(self.nav_state) > 1 else self.nav_state[0]

    async def until(self, condition: Callable[[], bool], timeout_s: float) -> None:
        """Polls the condition once per second of the clock until it holds, within the timeout.

        Args:
            condition: what to wait for.
            timeout_s: s, how long it may take.

        Raises:
            TimeoutError: it does not hold within the timeout.
        """
        self.calls.append(("until", (), {"timeout_s": timeout_s}))
        start = self.now_s
        while not condition():
            self.now_s += 1.0
            if self.now_s - start > timeout_s:
                raise TimeoutError


def _run(procedure: Callable[[Ground], Coroutine[Any, Any, None]], ground: MockGround) -> None:
    """Runs a procedure to its end on a mock ground.

    Args:
        procedure: the scenario's procedure.
        ground: the mock ground.
    """
    coroutine = procedure(cast("Ground", ground))
    try:
        coroutine.send(None)
    except StopIteration:
        return
    pytest.fail("the procedure waited on something other than the mock ground")


def test_nav_is_initialized_from_the_tracked_state_at_the_time_it_is_given() -> None:
    """After the wait the tracked state goes up as of the clock, then nav is waited on to leave idle."""
    ground = MockGround(["idle", "idle", "running"])

    _run(lambda g: initialize_nav_from_tracking(g, after_s=30.0), ground)

    names = [call[0] for call in ground.calls]
    assert names == ["sleep", "truth", "send", "until"]
    assert ground.calls[0][1] == (30.0,)
    _, (command,), arguments = ground.calls[2]
    assert command == "nav.initNavState"
    assert arguments.keys() == {"epoch", "attitude", "position", "velocity"}
    assert arguments["epoch"] == 30.0
    assert arguments["attitude"] is TRUTH["q_BN"]
    assert arguments["position"] is TRUTH["r_N"]
    assert arguments["velocity"] is TRUTH["v_N"]
    assert ground.calls[3][2] == {"timeout_s": 5.0}


def test_nav_that_stays_idle_fails_the_scenario_within_five_seconds() -> None:
    """A nav that never leaves idle, or never reports, times the procedure out."""
    ground = MockGround([None])

    with pytest.raises(TimeoutError):
        _run(lambda g: initialize_nav_from_tracking(g, after_s=30.0), ground)


@pytest.mark.parametrize(
    ("scenario", "name"),
    [(leo500, "leo500"), (leo400, "leo400")],
    ids=["leo500", "leo400"],
)
def test_a_leo_scenario_runs_5700_s_and_initializes_nav_60_s_after_boot(
    scenario: Callable[[Ground], Coroutine[Any, Any, None]], name: str
) -> None:
    """Each scenario names its WiseDynamics scenario, runs 5700 s, and sends nav the tracked state at t = 60 s.

    Args:
        scenario: the scenario's procedure.
        name: the WiseDynamics scenario it flies.
    """
    ground = MockGround(["running"])

    _run(scenario, ground)

    marks = {mark.name: mark.args for mark in scenario.pytestmark}  # ty: ignore[missing-attribute]
    assert marks["sim_scenario"] == (name,)
    assert marks["sim_duration_s"] == (5700.0,)
    assert ground.calls[0] == ("sleep", (60.0,), {})
    assert ground.calls[2][2]["epoch"] == 60.0
