// Runs the deployment's active components on the caller's thread.
#ifndef SIM_COOPERATIVE_HPP
#define SIM_COOPERATIVE_HPP

#include "Fw/DataStructures/Array.hpp"
#include "Os/Queue.hpp"
#include "Os/Task.hpp"

namespace Sim {

//! Registers every task and queue the deployment creates, and runs the tasks one step at a time.
//! A task drains the queue of the component with its name.
class Cooperative final : public Os::TaskRegistry, public Os::QueueRegistry {
  public:
    //! The tasks and the queues a deployment may have, sized against MockReposting's 6 tasks and 7 queues, the most a
    //! configuration has, a margin of 58 and 57. One more asserts, at boot.
    static constexpr FwSizeType CAPACITY = 64;

    //! Adds a task, in start() order, paired with the one queue of its name; asserts when a queue was refused or
    //! there is not exactly one.
    void addTask(Os::Task* task) override;
    void removeTask(Os::Task* task) override;
    //! Registers a queue; refuses it and asserts when CAPACITY are registered.
    void registerQueue(Os::Queue* queue) override;

    //! Runs every task's routine once, when a queue a task drains holds a message. Returns a drained queue that
    //! still holds messages after it, else nullptr.
    const Os::Queue* pumpRound();

    //! A queue that has reached its depth since it was created, else nullptr. A message sent past a full queue is
    //! dropped or asserts.
    const Os::Queue* full() const;

  private:
    const Os::Queue* pending() const;

    Fw::Array<Os::Task*, CAPACITY> m_tasks{};
    FwSizeType m_taskCount = 0;
    Fw::Array<Os::Queue*, CAPACITY> m_queues{};
    FwSizeType m_queueCount = 0;
    Fw::Array<Os::Queue*, CAPACITY> m_drained{};
    FwSizeType m_drainedCount = 0;
    //! A queue was refused for want of room; addTask asserts on it.
    bool m_queueRefused = false;
};

}  // namespace Sim

#endif
