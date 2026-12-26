// A test mock both builds fly as an actuator: each step it sends one fixed wheel command and counts it.
#ifndef MOCKGNC_ACTUATOR_HPP
#define MOCKGNC_ACTUATOR_HPP

#include "fsw/mock/actuator/ActuatorComponentAc.hpp"

namespace MockGnc {

class Actuator final : public ActuatorComponentBase {
  public:
    explicit Actuator(const char* compName);

  private:
    //! Counts the step, then sends the command, as actuator.py's.
    void schedIn_handler(FwIndexType portNum, U32 context) override;

    //! Counts the mark, and writes it wide.
    void mark_cmdHandler(FwOpcodeType opCode, U32 cmdSeq) override;

    //! Writes its argument to `echoed`, as read.
    void echo_cmdHandler(FwOpcodeType opCode, U32 cmdSeq, I16 value) override;

    //! Counts a step or a mark in `tally`, which stops at U32's largest.
    void count();

    U32 m_tally = 0;
};

}  // namespace MockGnc

#endif
