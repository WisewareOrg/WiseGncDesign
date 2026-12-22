#include "fsw/fprime/platform/Cooperative.hpp"

#include "Fw/Types/Assert.hpp"

#include <chrono>

namespace Sim {

void Cooperative::addTask(Os::Task* task) {
    FW_ASSERT(this->m_taskCount < CAPACITY);
    this->m_tasks[this->m_taskCount++] = task;
}

void Cooperative::removeTask(Os::Task* task) {
    // The bound on i lets -Warray-bounds see the subscript stays inside the array.
    FwSizeType kept = 0;
    for (FwSizeType i = 0; i < this->m_taskCount && i < CAPACITY; i++) {
        if (this->m_tasks[i] != task) {
            this->m_tasks[kept++] = this->m_tasks[i];
        }
    }
    this->m_taskCount = kept;
}

void Cooperative::registerQueue(Os::Queue* queue) {
    FW_ASSERT(this->m_queueCount < CAPACITY, static_cast<FwAssertArgType>(this->m_queueCount));
    this->m_queues[this->m_queueCount++] = queue;
}

const Os::Queue* Cooperative::pending() const {
    for (FwSizeType i = 0; i < this->m_queueCount; i++) {
        Os::Queue* const queue = this->m_queues[i];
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
            this->m_lastRounds = round;
            if (round > this->m_maxRounds) {
                this->m_maxRounds = round;
            }
            return nullptr;
        }
        for (FwSizeType i = 0; i < this->m_taskCount; i++) {
            if (this->timing) {
                const auto t0 = std::chrono::steady_clock::now();
                this->m_tasks[i]->invokeRoutine();
                this->taskNs[i] += static_cast<U64>(
                    std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now() - t0).count());
                this->taskRuns[i]++;
            } else {
                this->m_tasks[i]->invokeRoutine();
            }
        }
    }
    return this->pending();
}

}  // namespace Sim
