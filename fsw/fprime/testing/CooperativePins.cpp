#include "fsw/fprime/testing/CooperativePins.hpp"

#include <memory>
#include <stdexcept>
#include <utility>

#include "Fw/Types/Assert.hpp"
#include "Fw/Types/String.hpp"
#include "Os/Queue.hpp"
#include "Os/Task.hpp"
#include "fsw/fprime/platform/Cooperative.hpp"

namespace CooperativePins {

namespace {

class RecordingHook final : public Fw::AssertHook {
  public:
    void reportAssert(FILE_NAME_ARG file,
                      FwSizeType lineNo,
                      FwSizeType /*numArgs*/,
                      FwAssertArgType /*arg1*/,
                      FwAssertArgType /*arg2*/,
                      FwAssertArgType /*arg3*/,
                      FwAssertArgType /*arg4*/,
                      FwAssertArgType /*arg5*/,
                      FwAssertArgType /*arg6*/) override {
        m_record.push_back(Asserted{file, lineNo});
    }

    void doAssert() override {}

    std::vector<Asserted> take() { return std::exchange(m_record, {}); }

  private:
    std::vector<Asserted> m_record;
};

RecordingHook g_hook;

void noRoutine(void* /*argument*/) {}

}  // namespace

void recordAsserts() {
    g_hook.registerHook();
}

FwSizeType capacity() {
    return Sim::Cooperative::CAPACITY;
}

struct Cooperative::State {
    Sim::Cooperative cooperative;
    std::vector<std::unique_ptr<Os::Queue>> queues;
    std::vector<std::unique_ptr<Os::Task>> tasks;
};

Cooperative::Cooperative() : m_state(std::make_unique<State>()) {}

Cooperative::~Cooperative() = default;

std::vector<Asserted> Cooperative::registerQueue(const std::string& name) {
    auto queue = std::make_unique<Os::Queue>();
    const Os::Queue::Status status = queue->create(0, Fw::String(name.c_str()), 1, 1);
    if (status != Os::Queue::OP_OK || !g_hook.take().empty()) {
        throw std::runtime_error("creating the queue " + name + " failed");
    }
    m_state->queues.push_back(std::move(queue));
    m_state->cooperative.registerQueue(m_state->queues.back().get());
    return g_hook.take();
}

std::vector<Asserted> Cooperative::addTask(const std::string& name) {
    auto task = std::make_unique<Os::Task>();
    const Os::Task::Status status = task->start(Os::Task::Arguments(Fw::String(name.c_str()), noRoutine));
    if (status != Os::Task::OP_OK || !g_hook.take().empty()) {
        throw std::runtime_error("starting the task " + name + " failed");
    }
    m_state->tasks.push_back(std::move(task));
    m_state->cooperative.addTask(m_state->tasks.back().get());
    return g_hook.take();
}

}  // namespace CooperativePins
