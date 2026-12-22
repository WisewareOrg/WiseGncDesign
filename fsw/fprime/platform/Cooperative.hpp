// Runs the deployment's active components on the caller's thread.
#ifndef SIM_COOPERATIVE_HPP
#define SIM_COOPERATIVE_HPP

#include "Fw/DataStructures/Array.hpp"
#include "Os/Queue.hpp"
#include "Os/Task.hpp"

namespace Sim {

//! Registers every task and queue the deployment creates, and runs the tasks one step at a time.
class Cooperative final : public Os::TaskRegistry, public Os::QueueRegistry {
  public:
    //! The rounds pump() runs by default before it gives up on a queue.
    static constexpr FwSignedSizeType MAX_ROUNDS = 1000;

    //! The tasks and the queues a deployment may have; one more asserts, at boot. The deployment has 2 tasks and 2
    //! queues (cmdDisp, prmDb) at most; 64 is a round bound above it.
    static constexpr FwSizeType CAPACITY = 64;

    //! Adds a task, in start() order.
    void addTask(Os::Task* task) override;
    void removeTask(Os::Task* task) override;
    void registerQueue(Os::Queue* queue) override;

    //! Runs every task's routine, round by round, until no registered queue holds a message.
    //! Returns a queue that still holds messages after `rounds` rounds, else nullptr.
    const Os::Queue* pump(FwSignedSizeType rounds = MAX_ROUNDS);

    //! SPIKE: the rounds the last pump ran, and the most any pump has run.
    FwSignedSizeType lastRounds() const { return this->m_lastRounds; }
    FwSignedSizeType maxRounds() const { return this->m_maxRounds; }

  private:
    const Os::Queue* pending() const;
    FwSignedSizeType m_lastRounds = 0;
    FwSignedSizeType m_maxRounds = 0;

    Fw::Array<Os::Task*, CAPACITY> m_tasks{};
    FwSizeType m_taskCount = 0;
    Fw::Array<Os::Queue*, CAPACITY> m_queues{};
    FwSizeType m_queueCount = 0;
};

}  // namespace Sim

#endif
