#include "fsw/fprime/platform/Cooperative.hpp"

#include "Fw/Types/Assert.hpp"

namespace Sim {

void Cooperative::addTask(Os::Task* task) {
    FW_ASSERT(this->m_taskCount < CAPACITY);
    this->m_tasks[this->m_taskCount++] = task;
}

void Cooperative::removeTask(Os::Task* task) {
    FwSizeType kept = 0;
    for (FwSizeType i = 0; i < this->m_taskCount; i++) {
        if (this->m_tasks[i] != task) {
            this->m_tasks[kept++] = this->m_tasks[i];
        }
    }
    this->m_taskCount = kept;
}

void Cooperative::registerQueue(Os::Queue* queue) {
    const Fw::Success queued = this->m_queues.enqueue(queue);
    FW_ASSERT(queued == Fw::Success::SUCCESS, static_cast<FwAssertArgType>(this->m_queues.getSize()));
}

const Os::Queue* Cooperative::pending() const {
    for (FwSizeType i = 0; i < this->m_queues.getSize(); i++) {
        Os::Queue* const queue = this->m_queues.at(i);
        if (queue->getMessagesAvailable() > 0) {
            return queue;
        }
    }
    return nullptr;
}

const Os::Queue* Cooperative::pump(int rounds) {
    for (int round = 0; round < rounds; round++) {
        if (this->pending() == nullptr) {
            return nullptr;
        }
        for (FwSizeType i = 0; i < this->m_taskCount; i++) {
            this->m_tasks[i]->invokeRoutine();
        }
    }
    return this->pending();
}

}  // namespace Sim
