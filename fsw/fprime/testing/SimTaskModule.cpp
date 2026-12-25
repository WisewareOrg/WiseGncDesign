// `_sim_task`, an Os::Task on SimTask, its delegate chosen at link time as the deployment's is, for sim_task_test.py.
#include <pybind11/pybind11.h>

#include "Fw/Time/TimeInterval.hpp"
#include "Os/Task.hpp"

namespace py = pybind11;

namespace {

//! Holds an Os::Task: pybind11 binds a class by its type_info, which F´'s -fno-rtti build of Os::Task does not emit.
struct Task {
    Os::Task task;
};

}  // namespace

PYBIND11_MODULE(_sim_task, m) {
    m.doc() = "An Os::Task whose delegate is the deployment's SimTask, and F´'s static delay on it.";

    py::enum_<Os::Task::SuspensionType>(m, "SuspensionType", "F´'s two kinds of suspension.")
        .value("INTENTIONAL", Os::Task::SuspensionType::INTENTIONAL)
        .value("UNINTENTIONAL", Os::Task::SuspensionType::UNINTENTIONAL);

    py::class_<Task>(m, "Task", "An Os::Task, never started.")
        .def(py::init<>())
        .def(
            "suspend", [](Task& held, Os::Task::SuspensionType type) { held.task.suspend(type); }, py::arg("type"),
            "Os::Task::suspend of the type.")
        .def(
            "resume", [](Task& held) { held.task.resume(); }, "Os::Task::resume.")
        .def(
            "has_handle", [](Task& held) { return held.task.getHandle() != nullptr; },
            "Whether Os::Task::getHandle gives a handle.");

    m.def(
        "delay",
        [](U32 seconds, U32 microseconds) {
            return static_cast<int>(Os::Task::delay(Fw::TimeInterval(seconds, microseconds)));
        },
        py::arg("seconds"), py::arg("microseconds"), "Os::Task::delay of the interval; returns its status.");

    m.attr("OP_OK") = static_cast<int>(Os::Task::OP_OK);
}
