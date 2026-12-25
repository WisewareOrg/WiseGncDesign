// The classic fourth-order Runge–Kutta step: rk4.py's, for the F´ build.
#ifndef RK4_RK4_HPP
#define RK4_RK4_HPP

namespace Rk4 {

//! One RK4 step of dy/dt = fun(t, y, args...) from t to t + h, returning the state at t + h.
//! State is any type with + and Scalar *, such as an Eigen vector.
template <typename Scalar, typename Fun, typename State, typename... Args>
State step(const Fun& fun, Scalar t, const State& y, Scalar h, const Args&... args) {
    constexpr Scalar half = 0.5;
    constexpr Scalar midpointWeight = 2.0;
    // State(...) evaluates each stage's Eigen expression before fun takes it.
    const State k1 = fun(t, y, args...);
    const State k2 = fun(t + half * h, State(y + half * h * k1), args...);
    const State k3 = fun(t + half * h, State(y + half * h * k2), args...);
    const State k4 = fun(t + h, State(y + h * k3), args...);
    // The weights 1/6, 2/6, 2/6 and 1/6, as rk4.py divides h by 6.
    return y + (h / Scalar{6}) * (k1 + midpointWeight * k2 + midpointWeight * k3 + k4);
}

}  // namespace Rk4

#endif
