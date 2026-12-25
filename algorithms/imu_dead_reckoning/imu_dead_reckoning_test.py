"""The IMU dead reckoner's smoke tests, and its gross check's.

Flight conditions with closed forms check the algorithm alone, with no simulator.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import h5py
import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from wise_dynamics.basilisk import ImuSpacecraft
from wise_dynamics.basilisk.scenarios.leo500 import Leo500

from algorithms.imu_dead_reckoning import gross_check
from algorithms.imu_dead_reckoning.gross_check import bound_inputs, violations
from algorithms.imu_dead_reckoning.imu_dead_reckoning import (
    ImuDeadReckoner,
    _q_dot,
    parameters,
)
from fsw.codegen.fpp_types import Gnc

_IDENTITY = np.eye(3)
# The tests' IMU mounting [PB]: the platform frame is the body frame.
_ZERO3 = np.zeros(3)
# A position away from the origin for the attitude tests, which hold mu = 0 because gravity
# plays no part in attitude.
_AWAY_FROM_ORIGIN = np.array([7.0e6, 0.0, 0.0])
_Q_IDENTITY = np.array([1.0, 0.0, 0.0, 0.0])


def _propagate(
    ang_vel_platform: np.ndarray,
    accel_platform: np.ndarray,
    total_t: float,
    n_steps: int,
    q0: np.ndarray = _Q_IDENTITY,
    mu: float = 0.0,
    r0: np.ndarray = _AWAY_FROM_ORIGIN,
    v0: np.ndarray = _ZERO3,
) -> ImuDeadReckoner:
    """A dead reckoner, mounted at identity, stepped `n_steps` equal steps to `total_t`.

    Args:
        ang_vel_platform: (3,) rad/s, the gyro reading held across every step, in the IMU
            platform frame.
        accel_platform: (3,) m/s^2, the accelerometer reading held across every step, in that
            frame.
        total_t: s, the time it is stepped to from t = 0.
        n_steps: the number of equal steps.
        q0: (4,) quaternion W X Y Z, the initial attitude of the body frame with respect to N.
        mu: m^3/s^2, the gravitational parameter.
        r0: (3,) m, the initial inertial position in N.
        v0: (3,) m/s, the initial inertial velocity in N.

    Returns:
        The stepped `ImuDeadReckoner`, holding `t`, `q_BN`, `r_BN_N` and `v_BN_N`.
    """
    reckoner = ImuDeadReckoner(Gnc.ImuDeadReckonerParameters(mu=mu, dcm_PB=_IDENTITY))
    reckoner.initNavState(epoch=0.0, attitude=q0, position=r0, velocity=v0)
    dt = total_t / n_steps
    for i in range(1, n_steps + 1):
        reckoner.step(t=i * dt, imu=Gnc.ImuReading(ang_vel_platform, accel_platform))
    return reckoner


def test_it_boots_idle_and_writes_only_navstate_until_commanded() -> None:
    """Booted, each step writes `navState` idle and nothing else, holding no state."""
    reckoner = ImuDeadReckoner(Gnc.ImuDeadReckonerParameters(mu=0.0, dcm_PB=_IDENTITY))

    outputs, written = reckoner.step(t=1.0, imu=Gnc.ImuReading(_ZERO3, _ZERO3))

    assert type(outputs) is Gnc.ImuDeadReckonerOutputs
    assert written == Gnc.ImuDeadReckonerTelemetry(navState="idle")
    assert not hasattr(reckoner, "q_BN")


def test_the_command_writes_navstate_alone_and_the_next_step_propagates_from_its_epoch() -> None:
    """`initNavState` writes only `navState`; the step after it propagates from the epoch.

    At rest with mu = 0, a state at epoch 60 s with velocity v is at r0 + v (61 - 60) at t = 61 s.
    """
    reckoner = ImuDeadReckoner(Gnc.ImuDeadReckonerParameters(mu=0.0, dcm_PB=_IDENTITY))
    velocity = np.array([1.0, 2.0, 3.0])

    commanded = reckoner.initNavState(epoch=60.0, attitude=_Q_IDENTITY, position=_AWAY_FROM_ORIGIN, velocity=velocity)
    _, stepped = reckoner.step(t=61.0, imu=Gnc.ImuReading(_ZERO3, _ZERO3))

    assert commanded == Gnc.ImuDeadReckonerTelemetry(navState="initialized")
    assert stepped.navState == "propagated"
    assert stepped.bodyEciPos is not None
    np.testing.assert_allclose(stepped.bodyEciPos, _AWAY_FROM_ORIGIN + velocity, rtol=1e-15)
    np.testing.assert_array_equal(stepped.bodyEciVel, velocity)
    np.testing.assert_array_equal(stepped.bodyEciAttitude, _Q_IDENTITY)


# Past a rotation of $\pi$ the quaternion's $q_w$ would turn negative; the step keeps $q_w \ge 0$,
# and the attitude still matches the axis-angle rotation $R(\omega t\,\hat e)$ of a constant rate
# $\omega$ about $\hat e$, as SciPy computes it.
def test_a_rotation_past_180_degrees_keeps_w_nonnegative_on_the_axis_angle_attitude() -> None:
    """A rotation past 180 degrees ends with W >= 0, within 1e-5 rad of SciPy's rotation.

    A 1 rad/s rate about body x for 1.2 pi s, in 4000 steps.
    """
    omega = 1.0  # rad/s
    axis = np.array([1.0, 0.0, 0.0])
    total_t = np.pi * 1.2  # theta = 1.2 pi > pi

    state = _propagate(omega * axis, _ZERO3, total_t, n_steps=4000)

    assert state.q_BN[0] >= 0.0
    estimate = Rotation.from_quat(state.q_BN, scalar_first=True)
    assert (estimate * Rotation.from_rotvec(omega * total_t * axis).inv()).magnitude() <= 1e-5  # ty: ignore[missing-union-attribute]


# RK4 on $\dot q = \tfrac12 q \otimes (0, \omega)$ drifts $|q|$ off 1 at sixth order in the step's
# angle, so a coarse step shows whether the step normalizes; a fine one would hide it.
def test_a_coarse_step_keeps_q_unit() -> None:
    """Twenty 0.5 s steps at 1 rad/s leave |q| = 1 to 1e-15."""
    state = _propagate(np.array([0.0, 0.6, 0.8]), _ZERO3, total_t=10.0, n_steps=20)

    assert abs(np.linalg.norm(state.q_BN) - 1.0) <= 1e-15


def test_a_commanded_quaternion_with_w_negative_is_held_with_w_nonnegative() -> None:
    """Commanded with -q, W < 0, the reckoner holds q."""
    q = Rotation.from_rotvec([0.3, -0.2, 0.1]).as_quat(scalar_first=True)

    reckoner = ImuDeadReckoner(Gnc.ImuDeadReckonerParameters(mu=0.0, dcm_PB=_IDENTITY))
    reckoner.initNavState(epoch=0.0, attitude=-q, position=_AWAY_FROM_ORIGIN, velocity=_ZERO3)

    np.testing.assert_array_equal(reckoner.q_BN, q)


# With gravity alone ($a_B = 0$), a circular orbit of radius $r_0$ has the mean motion
# $n = \sqrt{\mu / r_0^3}$ and the position
#
# $$r(t) = r_0\,(\cos nt,\ \sin nt,\ 0)$$
def test_gravity_alone_keeps_a_quarter_circular_orbit_on_the_analytic_position() -> None:
    """Gravity alone keeps a quarter circular orbit on its analytic position.

    At 1 s steps over a quarter of a 500 km circular orbit, the position lands within 1 m of the
    analytic one in N.
    """
    mu = 3.986004418e14  # m^3/s^2, Earth
    radius = 6_871_000.0  # m, about 500 km altitude
    n = np.sqrt(mu / radius**3)  # rad/s, mean motion
    n_steps = round((2.0 * np.pi / n / 4.0) / 1.0)

    state = _propagate(
        _ZERO3,
        _ZERO3,
        total_t=float(n_steps),
        n_steps=n_steps,
        mu=mu,
        r0=np.array([radius, 0.0, 0.0]),
        v0=np.array([0.0, np.sqrt(mu / radius), 0.0]),
    )

    theta = n * state.t
    expected_r = radius * np.array([np.cos(theta), np.sin(theta), 0.0])
    np.testing.assert_allclose(state.r_BN_N, expected_r, atol=1.0, err_msg="quarter-orbit position error exceeds 1 m")


# The quaternion kinematics agree with the direction cosine matrix derivative identity
#
# $$\dot C_{BN} = -[\omega\times]\,C_{BN}$$
def test_the_kinematics_match_the_dcm_derivative_for_a_nonaligned_rate() -> None:
    """The quaternion kinematics match the DCM derivative for a non-aligned rate.

    One 1e-5 s step at a 0.3 rad/s rate about z from a rotation of 0.4 rad about x matches
    dC_BN/dt = -[omega x] C_BN within 1e-3 per entry.
    """
    q0 = Rotation.from_rotvec([0.4, 0.0, 0.0]).as_quat(scalar_first=True)
    omega = np.array([0.0, 0.0, 0.3])
    reckoner = ImuDeadReckoner(Gnc.ImuDeadReckonerParameters(mu=0.0, dcm_PB=_IDENTITY))
    reckoner.initNavState(epoch=0.0, attitude=q0, position=_AWAY_FROM_ORIGIN, velocity=_ZERO3)
    dt = 1e-5

    _, state = reckoner.step(t=dt, imu=Gnc.ImuReading(omega, _ZERO3))

    c0 = Rotation.from_quat(q0, scalar_first=True).as_matrix().T
    c1 = Rotation.from_quat(state.bodyEciAttitude, scalar_first=True).as_matrix().T
    np.testing.assert_allclose(
        (c1 - c0) / dt,
        -np.cross(omega[:, None], c0, axis=0),
        atol=1e-3,
        err_msg="quaternion kinematics differ from the DCM derivative identity",
    )


def test_a_platform_rate_turns_the_body_by_the_mounting_s_transpose() -> None:
    """With the IMU mounted 90 degrees about z, a platform rate about x turns the body about -y.

    One 1e-3 s step at 0.3 rad/s matches scipy's rotation by the body rate `dcm_PB.T @ omega_P`,
    which a mounting applied the other way, or not at all, does not.
    """
    mounting = Rotation.from_euler("z", 90.0, degrees=True).as_matrix()
    omega_p = np.array([0.3, 0.0, 0.0])
    q0 = Rotation.from_rotvec([0.4, 0.0, 0.0]).as_quat(scalar_first=True)
    reckoner = ImuDeadReckoner(Gnc.ImuDeadReckonerParameters(mu=0.0, dcm_PB=mounting))
    reckoner.initNavState(epoch=0.0, attitude=q0, position=_AWAY_FROM_ORIGIN, velocity=_ZERO3)
    dt = 1e-3

    _, state = reckoner.step(t=dt, imu=Gnc.ImuReading(omega_p, _ZERO3))

    expected = Rotation.from_quat(q0, scalar_first=True) * Rotation.from_rotvec(mounting.T @ omega_p * dt)
    assert state.bodyEciAttitude is not None
    np.testing.assert_allclose(state.bodyEciAttitude, expected.as_quat(scalar_first=True), rtol=0, atol=1e-12)  # ty: ignore[missing-union-attribute]


@pytest.mark.parametrize("dt", [1e-3, 1e-4])
def test_q_dot_steps_the_attitude_as_scipy_rotates_it(dt: float) -> None:
    """A step q + dq/dt dt agrees with q rotated by omega dt in B, to first order in dt.

    Args:
        dt: s, the step, whose square bounds the agreement.
    """
    omega = np.array([0.3, -0.2, 0.5])
    for q in Rotation.random(200, random_state=5).as_quat(scalar_first=True):
        rotated = Rotation.from_quat(q, scalar_first=True) * Rotation.from_rotvec(omega * dt)
        expected = rotated.as_quat(scalar_first=True, canonical=False)  # ty: ignore[missing-union-attribute]
        expected *= np.sign(expected @ q)
        np.testing.assert_allclose(q + _q_dot(q, omega) * dt, expected, rtol=0, atol=dt**2)


def _still_run() -> dict[str, np.ndarray]:
    """A run whose estimate matches truth at every write, from a state commanded at t = 0.

    Returns:
        The run, as `read_run` returns it.
    """
    t_s = np.array([1.0, 2.0, 3.0])
    n = len(t_s)
    identity = np.tile([1.0, 0.0, 0.0, 0.0], (n, 1))
    r_n = np.tile([7.0e6, 0.0, 0.0], (n, 1))
    commands = [{"name": "nav.initNavState", "args": {"epoch": 0.0}, "response": "OK", "context": 1}]
    return {
        "t_s": t_s,
        "commands": np.asarray(json.dumps(commands)),
        "truth/q_BN": identity,
        "truth/omega_BN_B": np.zeros((n, 3)),
        "truth/v_N": np.zeros((n, 3)),
        "truth/r_N": r_n,
        "tlm/nav.bodyEciAttitude": identity.copy(),
        "tlm/nav.bodyEciVel": np.zeros((n, 3)),
        "tlm/nav.bodyEciPos": r_n.copy(),
        **{f"tlm_t/nav.bodyEci{name}": t_s for name in ("Attitude", "Vel", "Pos")},
        "draw_gyro_bias_P_rad_s": np.zeros(3),
        "draw_accel_bias_P_m_s2": np.zeros(3),
    }


def _write_run_file(path: Path, run: dict[str, np.ndarray]) -> None:
    """Write a run as the simulator lays a run file out: draws and command log as root attributes.

    Args:
        path: the run file to create.
        run: the run, as `read_run` returns it.
    """
    with h5py.File(path, "w") as f:
        for name, value in run.items():
            if name.startswith("draw_") or name == "commands":
                f.attrs[name] = str(value) if name == "commands" else value
            else:
                f[name] = value


def test_a_nan_error_is_a_violation() -> None:
    """A diverged estimate, whose error is NaN, fails the gross check instead of passing it."""
    run = _still_run()
    run["tlm/nav.bodyEciVel"][2, 0] = np.nan

    found = violations(run, **bound_inputs())

    assert [message.split()[0] for message in found] == ["velocity"]


def test_a_case_s_run_file_that_diverged_fails_the_gross_check_naming_the_metric(tmp_path: Path) -> None:
    """A case's run file that diverged in velocity fails the gross check on velocity alone.

    Args:
        tmp_path: where the run file is written.
    """
    run = _still_run()
    run["tlm/nav.bodyEciVel"][2, 0] = np.nan
    path = tmp_path / "run_0000.h5"
    _write_run_file(path, run)

    found = gross_check.gross_check(path)

    assert [message.split()[0] for message in found] == ["velocity"]


def test_a_case_s_run_file_matching_truth_passes_the_gross_check(tmp_path: Path) -> None:
    """A case whose estimate matches truth at every write passes: no message.

    Args:
        tmp_path: where the run file is written.
    """
    path = tmp_path / "run_0000.h5"
    _write_run_file(path, _still_run())

    assert gross_check.gross_check(path) == []


def test_the_bound_takes_each_sample_s_noise_from_the_density_and_the_tick() -> None:
    """The per-sample noise is the density over the square root of the base tick."""
    assert bound_inputs()["gyro_noise_std_rad_s"] == 5e-5
    assert bound_inputs()["accel_noise_std_m_s2"] == 5e-5


def test_a_longer_tick_lowers_each_sample_s_noise(monkeypatch: pytest.MonkeyPatch) -> None:
    """At a 4 s tick each sample carries half the density, as the IMU sampling every 4 s does.

    Args:
        monkeypatch: replaces the base tick for this test.
    """
    monkeypatch.setattr(gross_check, "tick_period", lambda _: 4.0)
    inputs = bound_inputs()
    assert inputs["gyro_noise_std_rad_s"] == ImuSpacecraft.gyro_noise_density_rad_s_rthz / 2
    assert inputs["accel_noise_std_m_s2"] == ImuSpacecraft.accel_noise_density_m_s2_rthz / 2


def test_the_bound_s_step_is_nav_s_integration_step_not_the_base_tick(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With a 0.5 s tick and nav running every second tick, `dt` is 1 s and each sample is per tick.

    Args:
        monkeypatch: replaces the base tick and the configuration's `navDivider` for this test.
    """
    monkeypatch.setattr(gross_check, "tick_period", lambda _: 0.5)
    monkeypatch.setattr(
        gross_check,
        "configuration_model",
        lambda _: SimpleNamespace(constants={"ImuDeadReckoning.navDivider": 2}),
    )

    inputs = bound_inputs()

    assert inputs["step_s"] == 1.0
    assert inputs["gyro_noise_std_rad_s"] == (ImuSpacecraft.gyro_noise_density_rad_s_rthz / np.sqrt(0.5))
    assert inputs["accel_noise_std_m_s2"] == (ImuSpacecraft.accel_noise_density_m_s2_rthz / np.sqrt(0.5))


def test_a_case_s_parameters_are_the_scenario_s_mu_and_its_vehicle_s_mounting() -> None:
    """`mu` is WiseDynamics' scenario's Earth's, and `dcm_PB` its vehicle's IMU mounting.

    The scenario and the vehicle are the ones the notebook's mission flies, built directly, so a
    renamed field in WiseDynamics fails this test.
    """
    vehicle = ImuSpacecraft()
    scenario = Leo500(vehicle)

    nav = parameters(scenario, vehicle)

    assert type(nav) is Gnc.ImuDeadReckonerParameters
    assert nav.mu == scenario.mu_m3_s2["earth"]
    np.testing.assert_array_equal(nav.dcm_PB, vehicle.imu.dcm_PB)
