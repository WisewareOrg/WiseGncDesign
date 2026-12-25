#include "fsw/mock/reposter/Reposter.hpp"

namespace MockGnc {

Reposter::Reposter(const char* compName) : ReposterComponentBase(compName) {}

void Reposter::schedIn_handler(FwIndexType, U32) {
    this->m_dispatched = 1;
    this->repostUnlessDone();
}

void Reposter::again_internalInterfaceHandler() {
    this->m_dispatched++;
    this->repostUnlessDone();
}

void Reposter::chain_cmdHandler(FwOpcodeType opCode, U32 cmdSeq, U32 length) {
    this->m_length = length;
    this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::OK);
}

void Reposter::repostUnlessDone() {
    if (this->m_dispatched < this->m_length) {
        this->again_internalInterfaceInvoke();
    }
}

}  // namespace MockGnc
