"""Wheel momentum: the wheel's spin-axis momentum stays within x of the commanded torque's integral.

Judges every SRS rung in the requirements tree that references this file, each with its own
x (N*m*s), p and c.
"""

from collections.abc import Callable

import numpy as np
import pytest
from matplotlib.figure import Figure
from wise_dynamics.sessions import CaseResults

from harness.requirements_tree import limit, rungs
from harness.runs import read_run


def wheel_momentum_error_N_m_s(  # noqa: N802 -- unit suffix, N for newton
    t_s: np.ndarray,
    momentum_N_m_s: np.ndarray,  # noqa: N803 -- unit suffix, N for newton
    t_written_s: np.ndarray,
    torque_N_m: np.ndarray,  # noqa: N803 -- unit suffix, N for newton
) -> np.ndarray:
    """|H - (H0 + integral of the commanded torque)| at each sample.

    A torque written at t_k acts from t_k until the next write, and none acts before the first: a
    zero torque held from the first sample stands for that, so every sample has a torque acting,
    and the integral up to t is the impulse at that torque's write plus the torque times the time
    since it.

    Args:
        t_s: (N,) s, the sample times, the first of which is H0's.
        momentum_N_m_s: (N,) N*m*s, the wheel's spin-axis momentum at each sample.
        t_written_s: (M,) s, each torque write's time, increasing.
        torque_N_m: (M,) N*m, the torque each write commanded.

    Returns:
        (N,) N*m*s.
    """
    t_w = np.concatenate(([t_s[0]], t_written_s))
    u = np.concatenate(([0.0], torque_N_m))
    impulse_at_write = np.concatenate(([0.0], np.cumsum(u[:-1] * np.diff(t_w))))
    k = np.searchsorted(t_w, t_s, side="right") - 1
    return np.abs(momentum_N_m_s - (momentum_N_m_s[0] + impulse_at_write[k] + u[k] * (t_s - t_w[k])))


@pytest.mark.parametrize("requirement_id", rungs(__file__))
def test_wheel_momentum(
    requirement_id: str,
    claimed_runs: Callable[[str], dict[str, CaseResults]],
    verdict: Callable[..., None],
) -> None:
    """Find the worst wheel momentum error of every claiming run, plot them, and judge the rung.

    Each run's error is taken at every dynamics step, against the torque the spinner wrote.

    Args:
        requirement_id: the rung judged.
        claimed_runs: the results of the tests claiming an ID.
        verdict: judges the requirement from each run's number and saves the plots.
    """
    x = limit(requirement_id, "x")
    worst, figures = {}, {}
    for nodeid, results in claimed_runs(requirement_id).items():
        worst[nodeid] = {}
        for case, path in results.runs.items():
            run = read_run(path)
            error = wheel_momentum_error_N_m_s(
                run["t_s"],
                run["truth/wheel_momentum"],
                run["tlm_t/spinner.wheelTorque"],
                run["tlm/spinner.wheelTorque"],
            )
            worst[nodeid][case] = float(np.max(error))
        figure = Figure(layout="constrained")
        axes = figure.subplots()
        axes.hist(list(worst[nodeid].values()), bins=30)
        axes.axvline(x, color="k", linestyle="--", label="X")
        axes.set(
            xlabel="worst wheel momentum error (N*m*s)",
            ylabel="runs",
            title=f"{requirement_id}: {nodeid.rsplit('::', 1)[-1]}",
        )
        axes.legend()
        figures[nodeid] = figure
    verdict(
        requirement_id,
        worst,
        figures,
        x=x,
        p=limit(requirement_id, "p"),
        c=limit(requirement_id, "c"),
    )
