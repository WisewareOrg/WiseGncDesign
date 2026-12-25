// `_sim_task`, the deployment's SimTask through F´'s Os::TaskInterface, for sim_task_test.py; an F´ assert ends the
// process, as the deployment's fatal route does.
#include <pybind11/pybind11.h>

#include "Fw/Time/TimeInterval.hpp"
#include "Os/Task.hpp"
#include "fsw/fprime/platform/SimTask.hpp"

void abortOnAssert();

namespace py = pybind11;

namespace {

//! Holds a SimTask, reached through the interface: pybind11 binds a class by its type_info, which F´'s -fno-rtti build
//! of Os::TaskInterface does not emit.
struct Task {
    Sim::SimTask sim;
    Os::TaskInterface& task() { return this->sim; }
};

}  // namespace

PYBIND11_MODULE(_sim_task, m) {
    m.doc() = "The deployment's SimTask through F´'s Os::TaskInterface; an F´ assert ends the process.";
    abortOnAssert();

    py::enum_<Os::TaskInterface::SuspensionType>(m, "SuspensionType", "F´'s two kinds of suspension.")
        .value("INTENTIONAL", Os::TaskInterface::SuspensionType::INTENTIONAL)
        .value("UNINTENTIONAL", Os::TaskInterface::SuspensionType::UNINTENTIONAL);

    py::class_<Task>(m, "Task", "A SimTask, never started.")
        .def(py::init<>())
        .def(
            "suspend", [](Task& held, Os::TaskInterface::SuspensionType type) { held.task().suspend(type); },
            py::arg("type"), "TaskInterface::suspend of the type.")
        .def(
            "resume", [](Task& held) { held.task().resume(); }, "TaskInterface::resume.")
        .def(
            "has_handle", [](Task& held) { return held.task().getHandle() != nullptr; },
            "Whether TaskInterface::getHandle gives a handle.");

    m.def(
        "delay",
        [](U32 seconds, U32 microseconds) {
            Task held;
            return static_cast<int>(held.task()._delay(Fw::TimeInterval(seconds, microseconds)));
        },
        py::arg("seconds"), py::arg("microseconds"),
        "TaskInterface::_delay of the interval on a SimTask; returns its status.");

    m.attr("OP_OK") = static_cast<int>(Os::TaskInterface::OP_OK);
}
