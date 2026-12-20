// The classic fourth-order Runge–Kutta step: rk4.py's, for the F´ build.
#ifndef RK4_RK4_HPP
#define RK4_RK4_HPP

namespace Rk4 {

//! One RK4 step of dy/dt = fun(t, y, args...) from t to t + h, returning the state at t + h.
//! State is any type with + and scalar *, such as an Eigen vector.
template <typename Fun, typename State, typename... Args>
State step(const Fun& fun, double t, const State& y, double h, const Args&... args) {
    // The classic weights: stages at t, t + h/2, t + h/2, t + h; y + h/6 (k1 + 2 k2 + 2 k3 + k4).
    constexpr double HALF = 0.5;
    constexpr double MIDPOINT_WEIGHT = 2.0;
    constexpr double WEIGHT_SUM = 6.0;
    // State(...) evaluates each stage's Eigen expression before fun takes it.
    const State k1 = fun(t, y, args...);
    const State k2 = fun(t + HALF * h, State(y + HALF * h * k1), args...);
    const State k3 = fun(t + HALF * h, State(y + HALF * h * k2), args...);
    const State k4 = fun(t + h, State(y + h * k3), args...);
    return y + (h / WEIGHT_SUM) * (k1 + MIDPOINT_WEIGHT * k2 + MIDPOINT_WEIGHT * k3 + k4);
}

}  // namespace Rk4

#endif
