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
    return this->make(this->receive(port), size);
}

const U8* LabBusDriver::makeTransmitBuffer(FwIndexType port, FwSizeType size) {
    return this->make(this->transmit(port), size);
}

bool LabBusDriver::hasReceiveBuffer(FwIndexType port) const {
    return this->receive(port).size > 0;
}

bool LabBusDriver::hasTransmitBuffer(FwIndexType port) const {
    return this->transmit(port).size > 0;
}

U8* LabBusDriver::make(Buffer& buffer, FwSizeType size) {
    FW_ASSERT(size <= CAPACITY, static_cast<FwAssertArgType>(size));
    (void)std::memset(buffer.bytes.getElements(), 0, size);
    buffer.size = size;
    return buffer.bytes.getElements();
}

void LabBusDriver::push() {
    for (FwIndexType port = 0; port < PORTS; port++) {
        Buffer& receive = this->receive(port);
        if (receive.size == 0) {
            continue;
        }
        Fw::ExternalSerializeBuffer wrapper(receive.bytes.getElements(), receive.size);
        Fw::SerializeStatus status = wrapper.setBuffLen(receive.size);
        FW_ASSERT(status == Fw::FW_SERIALIZE_OK, static_cast<FwAssertArgType>(status));
        status = this->busOut_out(port, wrapper);
        FW_ASSERT(status == Fw::FW_SERIALIZE_OK, static_cast<FwAssertArgType>(port),
                  static_cast<FwAssertArgType>(status));
        FW_ASSERT(wrapper.getDeserializeSizeLeft() == 0, static_cast<FwAssertArgType>(port),
                  static_cast<FwAssertArgType>(wrapper.getDeserializeSizeLeft()));
    }
}

U32 LabBusDriver::takeWritten() {
    const U32 written = this->m_written;
    this->m_written = 0;
    return written;
}

void LabBusDriver::busIn_handler(FwIndexType portNum, Fw::LinearBufferBase& buffer) {
    Buffer& transmit = this->transmit(portNum);
    FW_ASSERT(buffer.getSize() == transmit.size, static_cast<FwAssertArgType>(portNum),
              static_cast<FwAssertArgType>(buffer.getSize()), static_cast<FwAssertArgType>(transmit.size));
    (void)std::memcpy(transmit.bytes.getElements(), buffer.getBuffAddr(), transmit.size);
    this->m_written |= 1U << portNum;
}

}  // namespace Bus
