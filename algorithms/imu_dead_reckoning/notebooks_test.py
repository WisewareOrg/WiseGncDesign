"""The IMU dead reckoner's notebooks, run end to end: the system tier."""

from pathlib import Path

import pytest

from harness.notebook import run_notebook
from lab import built


def test_the_notebook_runs_end_to_end() -> None:
    """Every cell of the algorithm notebook runs, the notebook-only cells included."""
    run_notebook(Path(__file__).with_name("imu_dead_reckoning.py"))


def test_the_parity_notebook_runs_end_to_end() -> None:
    """Every cell of the parity notebook runs, so the two builds agree on a twin per scenario."""
    if not built("ImuDeadReckoning"):
        pytest.skip("the F´ build is absent; run `just fsw`")
    run_notebook(Path(__file__).with_name("parity.py"))
