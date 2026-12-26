// The deployment's Python interface: a hand-written pybind11 module.
// One deployment per loaded copy: its component instances are the topology's globals.
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <string>
#include <vector>

#include "fsw/fprime/cdh/BusConverterPins.hpp"
#include "lab/pins/FprimePins.hpp"

namespace py = pybind11;

// Outside the init function, whose name holds the configuration's, each adapter has one name in every configuration's
// extension, so gcovr merges its coverage across them.
namespace {

void uplink(const py::bytes& frames) {
    Pins::uplink(reinterpret_cast<const U8*>(PyBytes_AS_STRING(frames.ptr())), py::len(frames));
}

py::memoryview receiveBuffer(FwIndexType port, FwSizeType size) {
    return py::memoryview::from_memory(Pins::receiveBuffer(port, size), static_cast<py::ssize_t>(size));
}

py::memoryview transmitBuffer(FwIndexType port, FwSizeType size) {
    return py::memoryview::from_memory(static_cast<const void*>(Pins::transmitBuffer(port, size)),
                                       static_cast<py::ssize_t>(size));
}

py::bytes telemetry() {
    const std::vector<U8> taken = Pins::takeTelemetry();
    return py::bytes(reinterpret_cast<const char*>(taken.data()), taken.size());
}

}  // namespace

PYBIND11_MODULE(WISE_FSW_MODULE, m) {
    m.doc() = "The WiseFsw F´ deployment, run inside the simulation's process; set up by boot, once per copy.";

    busConverterPins(m);

    // Python's exit functions run before any C++ global is destroyed. Without the teardown, BufferManager's destructor
    // frees its memory through ComFprime's allocator, a global of another unit whose life may already have ended.
    (void)py::module_::import("atexit").attr("register")(py::cpp_function(&Pins::powerOff));

    (void)m.def(
        "boot", &Pins::boot, py::arg("prm_path"), py::arg("parameter_ids"),
        "Sets the topology up and boots it at t = 0 s, every component idle: PrmDb loads prm_path, an absolute "
        "path whose directory is its sandbox. Raises ValueError for a relative path, one in the root directory or "
        "one longer than F´'s file names hold, and RuntimeError naming each of parameter_ids that is not valid once "
        "loaded. A copy boots once: a second boot raises RuntimeError.");

    (void)m.def("uplink", &uplink, py::arg("frames"),
                "Hands bytes to the deployment's radio as the ground's radio sends them: F´ frames, which F´'s uplink "
                "splits, deframes and routes. A command in them runs at the next step.");

    (void)m.def(
        "receive_buffer", &receiveBuffer, py::arg("port"), py::arg("size"),
        "Makes LabBusDriver.busOut[port]'s receive buffer of size bytes and returns it, writable: each step "
        "pushes its bytes out on the port. Raises IndexError for a port past the driver's, and RuntimeError for "
        "a port that already has one or after the first step.");

    (void)m.def(
        "transmit_buffer", &transmitBuffer, py::arg("port"), py::arg("size"),
        "Makes LabBusDriver.busIn[port]'s transmit buffer of size bytes and returns it, read-only: it holds the "
        "bytes the GNC last sent the port. Bytes of another size sent the port trip F´'s assert. Raises as "
        "receive_buffer does.");

    (void)m.def("step", &Pins::step, py::arg("t_ns"),
                "Sets the clock to t_ns (ns), runs the queued commands, pushes each receive buffer out on its "
                "LabBusDriver.busOut port in port order, ticks the rate groups once, then runs the active components "
                "until the frame's telemetry and events are downlinked. A buffer the connected port does "
                "not deserialize exactly trips F´'s assert. Returns the transmit buffers the step wrote, bit n for "
                "LabBusDriver.busIn[n].");

    (void)m.def("telemetry", &telemetry,
                "Every byte downlinked since the last call, oldest first: the F´ frames back to back, as the radio "
                "carries them.");
}
