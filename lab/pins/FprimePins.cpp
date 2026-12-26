#include "lab/pins/FprimePins.hpp"

#include <stdexcept>
#include <utility>

#include "Fw/Types/Assert.hpp"
#include "Os/Os.hpp"
#include "config/FppConstantsAc.hpp"
#include "fsw/fprime/platform/Cooperative.hpp"
#include WISE_FSW_TOPOLOGY_HEADER

namespace Pins {

namespace {

Sim::Cooperative g_cooperative;
bool g_booted = false;
bool g_stepped = false;

//! The rounds a pump runs before it gives up on a queue. Each round takes at least one message off a queue. Within
//! the operating limits (fsw/README.md: fewer than 10 commands between steps, at most one ID filter) a pump takes
//! off at most 315: the dispatcher's 27 (9 commands, each with its seqCmdBuff, handler message and compCmdStat),
//! 9 handler messages on other components' queues, 99 on the events queue (9 commands of 10 each, with
//! DUMP_FILTER_STATE and one ID filter the most, and 9 of boot's), and at ComQueue 90 event packets and 90
//! statuses. The margin is 685; one more round raises, naming the queue.
constexpr FwSignedSizeType MAX_ROUNDS = 1000;

//! What the flight downlinked since Python last took it, copied from GroundLink as it fills.
std::vector<U8> g_downlink;

//! The parameter file the topology is set up with, and its directory; its teardown takes them too.
std::string g_prmPath;
std::string g_prmDirectory;

//! Copies GroundLink's frames out and empties it.
void drain() {
    Cdh::GroundLink& link = WiseFsw::groundLink;
    const Fw::ConstByteArray bytes = link.downlinked();
    (void)g_downlink.insert(g_downlink.end(), bytes.bytes, bytes.bytes + bytes.size);
    link.clearDownlink();
}

//! Refuses a port LabBusDriver lacks; the driver is asked about a port only after this.
void checkPortInRange(FwIndexType port) {
    if (port < 0 || port >= Bus::LabBusDriver::PORTS) {
        throw std::out_of_range("port " + std::to_string(port) + " is past LabBusDriver's " +
                                std::to_string(Bus::LabBusDriver::PORTS) + " ports");
    }
}

//! Refuses a buffer on a port that already has one, or after the first step; taken is the driver's answer for the port.
void checkBufferFree(FwIndexType port, bool taken, const char* direction) {
    if (taken) {
        throw std::runtime_error("port " + std::to_string(port) + " already has a " + direction + " buffer");
    }
    if (g_stepped) {
        throw std::runtime_error(std::string("a ") + direction + " buffer is made at boot, not after the first step");
    }
}

//! Runs the active components round by round, draining GroundLink after each, until no queue they drain holds a
//! message, and raises a queue that reached its depth or did not drain, naming it. GroundLink is empty when it
//! starts: a frame is sent only from ComQueue's queued messages, which run only inside a round.
void pumpOrRaise() {
    const FwSizeType held = WiseFsw::groundLink.downlinked().size;
    FW_ASSERT(held == 0, static_cast<FwAssertArgType>(held));
    const Os::Queue* stuck = g_cooperative.pumpRound();
    drain();
    for (FwSignedSizeType round = 1; stuck != nullptr && round < MAX_ROUNDS; round++) {
        stuck = g_cooperative.pumpRound();
        drain();
    }
    const Os::Queue* full = g_cooperative.full();
    if (full != nullptr) {
        throw std::runtime_error("queue " + std::string(full->getName().toChar()) + " reached its depth " +
                                 std::to_string(full->getDepth()) + ": a message past it is dropped or asserts");
    }
    if (stuck != nullptr) {
        throw std::runtime_error("queue " + std::string(stuck->getName().toChar()) + " did not drain: messages left " +
                                 std::to_string(stuck->getMessagesAvailable()) + ", rounds " +
                                 std::to_string(MAX_ROUNDS));
    }
}

}  // namespace

void boot(const std::string& prm_path, const std::vector<FwPrmIdType>& parameter_ids) {
    if (g_booted) {
        throw std::runtime_error("already booted: power-cycle by loading a fresh copy");
    }
    const std::string directory = prm_path.substr(0, prm_path.rfind('/'));
    if (prm_path.empty() || prm_path.front() != '/' || directory.empty()) {
        throw std::invalid_argument("the parameter file " + prm_path +
                                    " is not an absolute path in a directory below the root");
    }
    // F´ resolves every file path in a buffer of FileNameStringSize bytes, its terminator included.
    const std::size_t longest = FileNameStringSize - 1;
    if (prm_path.size() > longest) {
        throw std::invalid_argument("the parameter file " + prm_path + " is " + std::to_string(prm_path.size()) +
                                    " bytes, past F´'s limit of " + std::to_string(longest) +
                                    " (FileNameStringSize less its terminator)");
    }
    g_booted = true;
    Os::init();
    Os::Task::registerTaskRegistry(&g_cooperative);
    Os::Queue::setRegistry(&g_cooperative);
    g_prmPath = prm_path;
    g_prmDirectory = directory;
    WiseFsw::setupTopology(WiseFsw::TopologyState{g_prmPath.c_str(), g_prmDirectory.c_str()});
    // Valid variant: the seed's byte, cleared before the first pump.
    U8 seeded = 0;
    Fw::Buffer frame(&seeded, 1);
    (void)WiseFsw::groundLink.get_send_InputPort(0)->invoke(frame);
    WiseFsw::groundLink.clearDownlink();
    std::string invalid;
    for (const FwPrmIdType id : parameter_ids) {
        Fw::ParamBuffer value;
        if (WiseFsw::prmDb.getPrm_handlerBase(0, id, value) != Fw::ParamValid::VALID) {
            invalid += (invalid.empty() ? "" : ", ") + std::to_string(id);
        }
    }
    if (!invalid.empty()) {
        throw std::runtime_error("parameters " + invalid + " are not valid after loading " + prm_path);
    }
}

void powerOff() {
    if (g_booted) {
        WiseFsw::teardown(WiseFsw::TopologyState{g_prmPath.c_str(), g_prmDirectory.c_str()});
    }
}

void uplink(const U8* bytes, FwSizeType size) {
    WiseFsw::groundLink.uplink(bytes, size);
}

U8* receiveBuffer(FwIndexType port, FwSizeType size) {
    checkPortInRange(port);
    checkBufferFree(port, WiseFsw::labBusDriver.hasReceiveBuffer(port), "receive");
    return WiseFsw::labBusDriver.makeReceiveBuffer(port, size);
}

const U8* transmitBuffer(FwIndexType port, FwSizeType size) {
    checkPortInRange(port);
    checkBufferFree(port, WiseFsw::labBusDriver.hasTransmitBuffer(port), "transmit");
    return WiseFsw::labBusDriver.makeTransmitBuffer(port, size);
}

U32 step(U64 t_ns) {
    g_stepped = true;
    WiseFsw::simTime.set(t_ns);
    pumpOrRaise();
    WiseFsw::labBusDriver.push();
    WiseFsw::simTime.tick();
    pumpOrRaise();
    return WiseFsw::labBusDriver.takeWritten();
}

std::vector<U8> takeTelemetry() {
    std::vector<U8> taken = std::move(g_downlink);
    g_downlink.clear();
    return taken;
}

}  // namespace Pins
