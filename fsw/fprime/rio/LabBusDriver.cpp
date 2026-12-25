#include "fsw/fprime/rio/LabBusDriver.hpp"

#include <cstring>

#include "Fw/Types/Assert.hpp"

namespace Bus {

LabBusDriver::LabBusDriver(const char* compName) : LabBusDriverComponentBase(compName) {}

LabBusDriver::Buffer& LabBusDriver::receive(FwIndexType port) {
    FW_ASSERT(port >= 0 && port < PORTS, static_cast<FwAssertArgType>(port));
    return this->m_receive[static_cast<FwSizeType>(port)];
}

const LabBusDriver::Buffer& LabBusDriver::receive(FwIndexType port) const {
    FW_ASSERT(port >= 0 && port < PORTS, static_cast<FwAssertArgType>(port));
    return this->m_receive[static_cast<FwSizeType>(port)];
}

LabBusDriver::Buffer& LabBusDriver::transmit(FwIndexType port) {
    FW_ASSERT(port >= 0 && port < PORTS, static_cast<FwAssertArgType>(port));
    return this->m_transmit[static_cast<FwSizeType>(port)];
}

const LabBusDriver::Buffer& LabBusDriver::transmit(FwIndexType port) const {
    FW_ASSERT(port >= 0 && port < PORTS, static_cast<FwAssertArgType>(port));
    return this->m_transmit[static_cast<FwSizeType>(port)];
}

U8* LabBusDriver::makeReceiveBuffer(FwIndexType port, FwSizeType size) {
    return LabBusDriver::make(this->receive(port), size);
}

const U8* LabBusDriver::makeTransmitBuffer(FwIndexType port, FwSizeType size) {
    return LabBusDriver::make(this->transmit(port), size);
}

bool LabBusDriver::hasReceiveBuffer(FwIndexType port) const {
    return this->receive(port).m_size > 0;
}

bool LabBusDriver::hasTransmitBuffer(FwIndexType port) const {
    return this->transmit(port).m_size > 0;
}

U8* LabBusDriver::make(Buffer& buffer, FwSizeType size) {
    FW_ASSERT(size <= CAPACITY, static_cast<FwAssertArgType>(size));
    (void)std::memset(buffer.m_bytes.getElements(), 0, size);
    buffer.m_size = size;
    return buffer.m_bytes.getElements();
}

void LabBusDriver::push() {
    for (FwIndexType port = 0; port < PORTS; port++) {
        Buffer& receive = this->receive(port);
        if (receive.m_size == 0) {
            continue;
        }
        Fw::ExternalSerializeBuffer wrapper(receive.m_bytes.getElements(), receive.m_size);
        Fw::SerializeStatus status = wrapper.setBuffLen(receive.m_size);
        FW_ASSERT(status == Fw::FW_SERIALIZE_OK, static_cast<FwAssertArgType>(status));
        status = this->busOut_out(port, wrapper);
        FW_ASSERT(status == Fw::FW_SERIALIZE_OK, static_cast<FwAssertArgType>(port),
                  static_cast<FwAssertArgType>(status));
        FW_ASSERT(wrapper.getDeserializeSizeLeft() == 0, static_cast<FwAssertArgType>(port),
                  static_cast<FwAssertArgType>(wrapper.getDeserializeSizeLeft()));
    }
}

U32 LabBusDriver::takeWritten() {
    U8 seedNarrow = 0;
    seedNarrow = static_cast<U8>(seedNarrow + 1);
    const I32 seedSigned = seedNarrow - 1;
    const U32 seedUnsigned = static_cast<U32>(seedSigned);
    const U32 written = this->m_written + seedUnsigned;
    this->m_written = 0;
    return written;
}

// NOLINTNEXTLINE(readability-identifier-naming) -- the name F´'s autocoder generates for this port or command handler
void LabBusDriver::busIn_handler(FwIndexType portNum, Fw::LinearBufferBase& buffer) {
    Buffer& transmit = this->transmit(portNum);
    FW_ASSERT(buffer.getSize() == transmit.m_size, static_cast<FwAssertArgType>(portNum),
              static_cast<FwAssertArgType>(buffer.getSize()), static_cast<FwAssertArgType>(transmit.m_size));
    (void)std::memcpy(transmit.m_bytes.getElements(), buffer.getBuffAddr(), transmit.m_size);
    this->m_written |= 1U << portNum;
}

}  // namespace Bus
