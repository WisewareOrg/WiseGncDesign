#include "fsw/fprime/platform/Cooperative.hpp"

#include "Fw/Types/Assert.hpp"

static_assert(FW_OBJECT_NAMES == 1, "a queue is matched to the task that drains it by the component's name");

namespace Sim {

void Cooperative::addTask(Os::Task* task) {
    FW_ASSERT(task != nullptr);
    FW_ASSERT(!this->m_queueRefused);
    FW_ASSERT(this->m_taskCount < CAPACITY);
    this->m_tasks[this->m_taskCount++] = task;
    const Os::TaskString name = task->getName();
    Os::Queue* drained = nullptr;
    FwSizeType matches = 0;
    for (FwSizeType i = 0; i < this->m_queueCount; i++) {
        if (this->m_queues[i]->getName() == name) {
            drained = this->m_queues[i];
            matches++;
        }
    }
    FW_ASSERT(matches == 1, static_cast<FwAssertArgType>(matches));
    FW_ASSERT(this->m_drainedCount < CAPACITY, static_cast<FwAssertArgType>(this->m_drainedCount));
    this->m_drained[this->m_drainedCount++] = drained;
}

void Cooperative::removeTask(Os::Task* task) {
    FW_ASSERT(this->m_drainedCount == this->m_taskCount, static_cast<FwAssertArgType>(this->m_drainedCount));
    FW_ASSERT(this->m_taskCount <= CAPACITY, static_cast<FwAssertArgType>(this->m_taskCount));
    // Bounded by CAPACITY, with kept <= i, so no subscript leaves the arrays whatever the count holds.
    // Indexed directly: operator[]'s assert may return, so through it Release's -Warray-bounds sees kept at CAPACITY.
    Fw::Array<Os::Task*, CAPACITY>::Elements& tasks = this->m_tasks.getElements();
    Fw::Array<Os::Queue*, CAPACITY>::Elements& drained = this->m_drained.getElements();
    FwSizeType kept = 0;
    for (FwSizeType i = 0; i < CAPACITY; i++) {
        if (i < this->m_taskCount && tasks[i] != task) {
            drained[kept] = drained[i];
            tasks[kept++] = tasks[i];
        }
    }
    this->m_taskCount = kept;
    this->m_drainedCount = kept;
}

void Cooperative::registerQueue(Os::Queue* queue) {
    // Runs from initComponents, where a failing FW_ASSERT returns in Release: a queue past CAPACITY is refused, and
    // addTask, which runs once the assert's route is connected, asserts on the refusal.
    const bool room = this->m_queueCount < CAPACITY;
    FW_ASSERT(room, static_cast<FwAssertArgType>(this->m_queueCount));
    if (room) {
        this->m_queues[this->m_queueCount++] = queue;
    } else {
        this->m_queueRefused = true;
    }
}

const Os::Queue* Cooperative::pending() const {
    for (FwSizeType i = 0; i < this->m_drainedCount; i++) {
        Os::Queue* const queue = this->m_drained[i];
        if (queue->getMessagesAvailable() > 0) {
            return queue;
        }
    }
    return nullptr;
}

const Os::Queue* Cooperative::pumpRound() {
    FW_ASSERT(this->m_taskCount <= CAPACITY);
    if (this->pending() == nullptr) {
        return nullptr;
    }
    for (FwSizeType i = 0; i < this->m_taskCount; i++) {
        this->m_tasks[i]->invokeRoutine();
    }
    return this->pending();
}

const Os::Queue* Cooperative::full() const {
    for (FwSizeType i = 0; i < this->m_queueCount; i++) {
        Os::Queue* const queue = this->m_queues[i];
        if (queue->getMessageHighWaterMark() >= queue->getDepth()) {
            return queue;
        }
    }
    return nullptr;
}

}  // namespace Sim
