#include "fsw/fprime/platform/Cooperative.hpp"

#include "Fw/Types/Assert.hpp"

static_assert(FW_OBJECT_NAMES == 1, "a queue is matched to the task that drains it by the component's name");

namespace Sim {

void Cooperative::addTask(Os::Task* task) {
    FW_ASSERT(task != nullptr);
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
    // The bounds on i and kept let -Warray-bounds see the subscripts stay inside the arrays.
    FW_ASSERT(this->m_drainedCount == this->m_taskCount, static_cast<FwAssertArgType>(this->m_drainedCount));
    FwSizeType kept = 0;
    for (FwSizeType i = 0; i < this->m_taskCount && i < CAPACITY && kept < CAPACITY; i++) {
        if (this->m_tasks[i] != task) {
            this->m_drained[kept] = this->m_drained[i];
            this->m_tasks[kept++] = this->m_tasks[i];
        }
    }
    this->m_taskCount = kept;
    this->m_drainedCount = kept;
}

void Cooperative::registerQueue(Os::Queue* queue) {
    FW_ASSERT(this->m_queueCount < CAPACITY, static_cast<FwAssertArgType>(this->m_queueCount));
    this->m_queues[this->m_queueCount++] = queue;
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

const Os::Queue* Cooperative::pump(FwSignedSizeType rounds) {
    FW_ASSERT(this->m_taskCount <= CAPACITY);
    for (FwSignedSizeType round = 0; round < rounds; round++) {
        if (this->pending() == nullptr) {
            return nullptr;
        }
        for (FwSizeType i = 0; i < this->m_taskCount; i++) {
            this->m_tasks[i]->invokeRoutine();
        }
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
