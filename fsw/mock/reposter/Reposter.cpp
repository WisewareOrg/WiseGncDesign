#include "fsw/mock/reposter/Reposter.hpp"

namespace MockGnc {

Reposter::Reposter(const char* compName) : ReposterComponentBase(compName) {}

void Reposter::schedIn_handler(FwIndexType, U32) {
    this->m_left = this->m_length;
    this->repostUnlessDone();
}

void Reposter::again_internalInterfaceHandler() {
    this->repostUnlessDone();
}

void Reposter::chain_cmdHandler(FwOpcodeType opCode, U32 cmdSeq, U32 length) {
    this->m_length = length;
    this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::OK);
}

void Reposter::repostUnlessDone() {
    const U32 left = this->m_left;
    if (left > 1U) {
        this->m_left = left - 1U;
        this->again_internalInterfaceInvoke();
    }
}

}  // namespace MockGnc
