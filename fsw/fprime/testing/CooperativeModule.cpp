// `_cooperative`, the deployment's Sim::Cooperative, for cooperative_test.py: each Cooperative a fresh one; an F´
// assert is recorded and returns, as F´'s route does before connectComponents in Release.
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <string>

#include "fsw/fprime/testing/CooperativePins.hpp"

namespace py = pybind11;

PYBIND11_MODULE(_cooperative, m) {
    m.doc() = "The deployment's Sim::Cooperative; an F´ assert is recorded and returns.";
    CooperativePins::recordAsserts();

    (void)py::class_<CooperativePins::Asserted>(m, "Asserted", "An F´ assert: the file and the line that asserted.")
        .def_readonly("file", &CooperativePins::Asserted::file)
        .def_readonly("line", &CooperativePins::Asserted::line)
        .def("__repr__", [](const CooperativePins::Asserted& asserted) {
            return asserted.file + ":" + std::to_string(asserted.line);
        });
    (void)py::class_<CooperativePins::Cooperative>(m, "Cooperative", "A fresh Sim::Cooperative.")
        .def(py::init<>())
        .def("register_queue", &CooperativePins::Cooperative::registerQueue, py::arg("name"),
             "Creates a queue of the name and registers it; returns the asserts the registration reported.")
        .def("add_task", &CooperativePins::Cooperative::addTask, py::arg("name"),
             "Starts a task of the name and adds it; returns the asserts the addition reported.");
    m.attr("CAPACITY") = CooperativePins::capacity();
}
