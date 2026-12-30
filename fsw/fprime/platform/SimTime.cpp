#include "fsw/fprime/platform/SimTime.hpp"

namespace Sim {

SimTime::SimTime(const char* compName) : SimTimeComponentBase(compName) {}

void SimTime::set(U64 nanoseconds) {
    this->m_seconds = static_cast<U32>(nanoseconds / 1000000000U);
    this->m_useconds = static_cast<U32>((nanoseconds % 1000000000U) / 1000U);
}

void SimTime::tick() {
    Os::RawTime t;
    (void)t.now();
    this->CycleOut_out(0, t);
}

// NOLINTNEXTLINE(readability-identifier-naming) -- the name F´'s autocoder generates for this port or command handler
void SimTime::timeGetPort_handler(FwIndexType, Fw::Time& time) {
    time.set(TimeBase::TB_PROC_TIME, 0, this->m_seconds, this->m_useconds);
}

}  // namespace Sim
