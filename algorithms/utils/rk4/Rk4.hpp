// The classic fourth-order Runge–Kutta step: rk4.py's, for the F´ build.
#ifndef RK4_RK4_HPP
#define RK4_RK4_HPP

#include <Fw/Types/BasicTypes.hpp>

namespace Rk4 {

//! One RK4 step of dy/dt = fun(t, y, args...) from t to t + h, returning the state at t + h.
//! State is any type with + and scalar *, such as an Eigen vector.
template <typename Fun, typename State, typename... Args>
State step(const Fun& fun, F64 t, const State& y, F64 h, const Args&... args) {
    constexpr F64 half = 0.5;
    constexpr F64 midpointWeight = 2.0;
    constexpr F64 weightSum = 6.0;
    // State(...) evaluates each stage's Eigen expression before fun takes it.
    const State k1 = fun(t, y, args...);
    const State k2 = fun(t + half * h, State(y + half * h * k1), args...);
    const State k3 = fun(t + half * h, State(y + half * h * k2), args...);
    const State k4 = fun(t + h, State(y + h * k3), args...);
    return y + (h / weightSum) * (k1 + midpointWeight * k2 + midpointWeight * k3 + k4);
}

}  // namespace Rk4

#endif
