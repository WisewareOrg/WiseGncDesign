// `_sim_task`, the deployment's SimTask through F´'s Os::TaskInterface, for sim_task_test.py: each call on a fresh
// SimTask, never started; an F´ assert ends the process, as the deployment's fatal route does.
#include <pybind11/pybind11.h>

#include "fsw/fprime/testing/SimTaskPins.hpp"

namespace py = pybind11;

PYBIND11_MODULE(_sim_task, m) {
    m.doc() = "The deployment's SimTask through F´'s Os::TaskInterface; an F´ assert ends the process.";
    SimTaskPins::abortOnAssert();

    (void)m.def("suspend", &SimTaskPins::suspend, py::arg("intentional"),
                "Suspends a fresh SimTask, intentionally or not.");
    (void)m.def("resume", &SimTaskPins::resume, "Resumes a fresh SimTask.");
    (void)m.def("has_handle", &SimTaskPins::hasHandle, "Whether a fresh SimTask's getHandle gives a handle.");
    (void)m.def("delay", &SimTaskPins::delay, py::arg("seconds"), py::arg("microseconds"),
                "A fresh SimTask's delay of the interval; returns its status.");
    m.attr("OP_OK") = SimTaskPins::opOk();
}
