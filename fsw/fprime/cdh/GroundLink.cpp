#include "fsw/fprime/cdh/GroundLink.hpp"

#include <cstring>

#include "Fw/Types/Assert.hpp"

namespace Cdh {

GroundLink::GroundLink(const char* compName) : GroundLinkComponentBase(compName) {}

void GroundLink::uplink(const U8* bytes, FwSizeType size) {
    FW_ASSERT(size == 0 || bytes != nullptr, static_cast<FwAssertArgType>(size));
    const FwSizeType reads = size / READ_BYTES + ((size % READ_BYTES != 0) ? 1 : 0);
    for (FwSizeType read = 0; read < reads; read++) {
        const FwSizeType offset = read * READ_BYTES;
        const FwSizeType count = (size - offset < READ_BYTES) ? (size - offset) : READ_BYTES;
        Fw::Buffer buffer = this->allocate_out(0, count);
        FW_ASSERT(buffer.isValid(), static_cast<FwAssertArgType>(count));
        (void)std::memcpy(buffer.getData(), bytes + offset, count);
        this->recv_out(0, buffer, Drv::ByteStreamStatus::OP_OK);
    }
}

void GroundLink::start() {
    this->ready_out(0);
}

Drv::ByteStreamStatus GroundLink::send_handler(FwIndexType, Fw::Buffer& sendBuffer) {
    FW_ASSERT(this->m_bytes + sendBuffer.getSize() <= BYTES, static_cast<FwAssertArgType>(this->m_bytes));
    (void)std::memcpy(&this->m_downlink.getElements()[this->m_bytes], sendBuffer.getData(), sendBuffer.getSize());
    this->m_bytes += sendBuffer.getSize();
    return Drv::ByteStreamStatus::OP_OK;
}

void GroundLink::recvReturnIn_handler(FwIndexType, Fw::Buffer& buffer) {
    this->deallocate_out(0, buffer);
}

}  // namespace Cdh