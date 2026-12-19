// Runs the deployment's active components on the caller's thread.
#ifndef SIM_COOPERATIVE_HPP
#define SIM_COOPERATIVE_HPP

#include "Fw/DataStructures/FifoQueue.hpp"
#include "Os/Queue.hpp"
#include "Os/Task.hpp"

namespace Sim {

//! Registers every task and queue the deployment creates, and runs the tasks one step at a time.
class Cooperative final : public Os::TaskRegistry, public Os::QueueRegistry {
  public:
    //! The rounds pump() runs by default before it gives up on a queue.
    static constexpr int MAX_ROUNDS = 1000;

    //! The tasks and the queues a deployment may have; one more asserts, at boot. The deployment has 2 tasks and 2
    //! queues (cmdDisp, prmDb) at most; 64 is a round bound above it.
    static constexpr FwSizeType CAPACITY = 64;

    //! Adds a task, in start() order.
    void addTask(Os::Task* task) override;
    void removeTask(Os::Task* task) override;
    void registerQueue(Os::Queue* queue) override;

    //! Runs every task's routine, round by round, until no registered queue holds a message.
    //! Returns a queue that still holds messages after `rounds` rounds, else nullptr.
    const Os::Queue* pump(int rounds = MAX_ROUNDS);

  private:
    const Os::Queue* pending() const;

    //! A plain array, which CPP-22 asks Fw/DataStructures containers to replace: removeTask keeps start() order, and
    //! no container offers an ordered remove.
    Os::Task* m_tasks[CAPACITY]{};
    FwSizeType m_taskCount = 0;
    Fw::FifoQueue<Os::Queue*, CAPACITY> m_queues{};
};

}  // namespace Sim

#endif
