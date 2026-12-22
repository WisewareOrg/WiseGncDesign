#include "fsw/fprime/cdh/GroundLink.hpp"

#include <cstring>

#include "Fw/Types/Assert.hpp"

namespace Cdh {

GroundLink::GroundLink(const char* compName) : GroundLinkComponentBase(compName) {}

void GroundLink::uplink(Fw::ComBuffer& packet, U32 context) {
    this->cmdOut_out(0, packet, context);
}

void GroundLink::cmdResponseIn_handler(FwIndexType, FwOpcodeType, U32 cmdSeq,
                                       const Fw::CmdResponse& response) {
    // The dispatcher returns the uplink's context in place of its own sequence number.
    const Fw::Success queued = this->m_responses.enqueue({cmdSeq, static_cast<I32>(response.e)});
    FW_ASSERT(queued == Fw::Success::SUCCESS, static_cast<FwAssertArgType>(cmdSeq));
}

Drv::ByteStreamStatus GroundLink::drvSendIn_handler(FwIndexType, Fw::Buffer& sendBuffer) {
    const FwSizeType size = sendBuffer.getSize();
    const Fw::Success queued = this->m_sizes.enqueue(static_cast<U32>(size));
    FW_ASSERT(queued == Fw::Success::SUCCESS, static_cast<FwAssertArgType>(this->m_sizes.getSize()));
    FW_ASSERT(this->m_bytes + size <= BYTES, static_cast<FwAssertArgType>(this->m_bytes));
    (void)std::memcpy(&this->m_downlink.getElements()[this->m_bytes], sendBuffer.getData(), size);
    this->m_bytes += size;
    this->m_frames++;
    return Drv::ByteStreamStatus::OP_OK;
}

}  // namespace Cdh
