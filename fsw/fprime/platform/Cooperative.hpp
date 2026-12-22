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
    //! The rounds pump() runs by default before it gives up on a queue.
    static constexpr FwSignedSizeType MAX_ROUNDS = 1000;

    //! The tasks and the queues a deployment may have; one more asserts, at boot. The deployment has 5 tasks and 6
    //! queues at most; 64 is a round bound above it.
    static constexpr FwSizeType CAPACITY = 64;

    //! Adds a task, in start() order.
    void addTask(Os::Task* task) override;
    void removeTask(Os::Task* task) override;
    void registerQueue(Os::Queue* queue) override;

    //! Runs every task's routine, round by round, until no queue a task drains holds a message.
    //! Returns a drained queue that still holds messages after `rounds` rounds, else nullptr.
    const Os::Queue* pump(FwSignedSizeType rounds = MAX_ROUNDS);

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
};

}  // namespace Sim

#endif
