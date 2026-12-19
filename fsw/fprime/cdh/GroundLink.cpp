#include "fsw/fprime/cdh/GroundLink.hpp"

#include <cstring>

#include "Fw/Types/Assert.hpp"

namespace Cdh {

GroundLink::GroundLink(const char* compName) : GroundLinkComponentBase(compName) {
    this->resetPacket();
}

void GroundLink::uplink(Fw::ComBuffer& packet, U32 context) {
    this->cmdOut_out(0, packet, context);
}

void GroundLink::flush() {
    if (this->m_packet.getNumEntries() == 0) {
        return;
    }
    const Fw::ComBuffer& buffer = this->m_packet.getBuffer();
    const Fw::Success queued = this->m_sizes.enqueue(static_cast<U32>(buffer.getSize()));
    FW_ASSERT(queued == Fw::Success::SUCCESS, static_cast<FwAssertArgType>(this->m_sizes.getSize()));
    FW_ASSERT(this->m_bytes + buffer.getSize() <= BYTES, static_cast<FwAssertArgType>(this->m_bytes));
    (void)std::memcpy(&this->m_downlink.getElements()[this->m_bytes], buffer.getBuffAddr(), buffer.getSize());
    this->m_bytes += buffer.getSize();
    this->resetPacket();
}

void GroundLink::resetPacket() {
    const Fw::SerializeStatus status = this->m_packet.resetPktSer();
    FW_ASSERT(status == Fw::FW_SERIALIZE_OK, static_cast<FwAssertArgType>(status));
}

void GroundLink::cmdResponseIn_handler(FwIndexType, FwOpcodeType, U32 cmdSeq,
                                       const Fw::CmdResponse& response) {
    // The dispatcher returns the uplink's context in place of its own sequence number.
    const Fw::Success queued = this->m_responses.enqueue({cmdSeq, static_cast<I32>(response.e)});
    FW_ASSERT(queued == Fw::Success::SUCCESS, static_cast<FwAssertArgType>(cmdSeq));
}

void GroundLink::tlmIn_handler(FwIndexType, FwChanIdType id, Fw::Time& timeTag, Fw::TlmBuffer& val) {
    Fw::SerializeStatus status = this->m_packet.addValue(id, timeTag, val);
    if (status == Fw::FW_SERIALIZE_NO_ROOM_LEFT) {
        this->flush();
        status = this->m_packet.addValue(id, timeTag, val);
    }
    FW_ASSERT(status == Fw::FW_SERIALIZE_OK, static_cast<FwAssertArgType>(status));
}

}  // namespace Cdh
