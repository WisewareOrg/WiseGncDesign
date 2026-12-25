#include "fsw/fprime/testing/SimTaskPins.hpp"

#include <cstdlib>

#include "Fw/Time/TimeInterval.hpp"
#include "Fw/Types/Assert.hpp"
#include "fsw/fprime/platform/SimTask.hpp"

namespace SimTaskPins {

namespace {

class AbortingHook final : public Fw::AssertHook {
  public:
    void doAssert() override { std::abort(); }
};

AbortingHook g_hook;

}  // namespace

void abortOnAssert() {
    g_hook.registerHook();
}

void suspend(bool intentional) {
    Sim::SimTask sim;
    Os::TaskInterface& task = sim;
    task.suspend(intentional ? Os::TaskInterface::SuspensionType::INTENTIONAL
                             : Os::TaskInterface::SuspensionType::UNINTENTIONAL);
}

void resume() {
    Sim::SimTask sim;
    Os::TaskInterface& task = sim;
    task.resume();
}

bool hasHandle() {
    Sim::SimTask sim;
    Os::TaskInterface& task = sim;
    return task.getHandle() != nullptr;
}

int delay(U32 seconds, U32 microseconds) {
    Sim::SimTask sim;
    Os::TaskInterface& task = sim;
    return static_cast<int>(task._delay(Fw::TimeInterval(seconds, microseconds)));
}

int opOk() {
    return static_cast<int>(Os::TaskInterface::OP_OK);
}

}  // namespace SimTaskPins
