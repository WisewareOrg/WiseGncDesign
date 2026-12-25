#include "fsw/fprime/platform/SimTask.hpp"

#include <chrono>
#include <thread>

#include "Fw/Types/Assert.hpp"
#include "Os/Delegate.hpp"

namespace Sim {

void SimTask::onStart() {}

Os::TaskInterface::Status SimTask::join() {
    return Status::OP_OK;
}

void SimTask::suspend(SuspensionType) {
    FW_ASSERT(0);
}

void SimTask::resume() {
    FW_ASSERT(0);
}

// NOLINTNEXTLINE(readability-identifier-naming) -- overrides F´'s Os::TaskInterface, which names it so
Os::TaskInterface::Status SimTask::_delay(const Fw::TimeInterval& interval) {
    std::this_thread::sleep_for(std::chrono::seconds(interval.getSeconds()));
    return Status::OP_OK;
}

bool SimTask::isCooperative() {
    return true;
}

Os::TaskHandle* SimTask::getHandle() {
    return reinterpret_cast<Os::TaskHandle*>(this);
}

Os::TaskInterface::Status SimTask::start(const Arguments&) {
    return Status::OP_OK;
}

}  // namespace Sim

namespace Os {

//! Makes SimTask the deployment's Os::Task, chosen at link time.
TaskInterface* TaskInterface::getDelegate(TaskHandleStorage& alignedNewMemory) {
    return Os::Delegate::makeDelegate<TaskInterface, Sim::SimTask>(alignedNewMemory);
}

}  // namespace Os
