#include "fsw/mock/actuator/Actuator.hpp"

#include <limits>

namespace MockGnc {

Actuator::Actuator(const char* compName) : ActuatorComponentBase(compName) {}

void Actuator::mark_cmdHandler(FwOpcodeType opCode, U32 cmdSeq) {
    this->count();
    Wide wide;
    for (FwSizeType i = 0; i < Wide::SIZE; i++) {
        wide[i] = 1000.0 * this->m_tally + static_cast<F64>(i);
    }
    this->tlmWrite_wide(wide);
    this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::OK);
}

void Actuator::echo_cmdHandler(FwOpcodeType opCode, U32 cmdSeq, I16 value) {
    this->tlmWrite_echoed(value);
    this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::OK);
}

void Actuator::schedIn_handler(FwIndexType, U32) {
    constexpr F64 TORQUE_SCALE = 1e-3;
    this->count();
    Gnc::WheelCommand command;
    Gnc::WheelCommand::Type_of_motorTorque& torque = command.get_motorTorque();
    for (FwSizeType i = 0; i < sizeof torque / sizeof torque[0]; i++) {
        torque[i] = static_cast<F64>(i + 1) * TORQUE_SCALE;
    }
    this->wheelOut_out(0, command);
}

void Actuator::count() {
    const U32 tally = this->m_tally;
    if (tally < std::numeric_limits<U32>::max()) {
        this->m_tally = tally + 1U;
    }
    this->tlmWrite_tally(this->m_tally);
}

}  // namespace MockGnc
