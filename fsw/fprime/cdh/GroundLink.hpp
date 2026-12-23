// The ground's side of the deployment: bytes up to the com stub as a radio driver reads them, and each frame F´
// downlinks.
#ifndef CDH_GROUNDLINK_HPP
#define CDH_GROUNDLINK_HPP

#include <cstring>

#include "Fw/DataStructures/Array.hpp"
#include "Fw/Types/ConstByteArray.hpp"
#include "Svc/FprimeProtocol/FrameHeaderSerializableAc.hpp"
#include "Svc/FprimeProtocol/FrameTrailerSerializableAc.hpp"
#include "Svc/Subtopologies/ComFprime/ComFprimeConfig/FppConstantsAc.hpp"
#include "fsw/fprime/cdh/GroundLinkComponentAc.hpp"

namespace Cdh {

class GroundLink final : public GroundLinkComponentBase {
  public:
    //! The most bytes one read hands the com stub: one buffer of the comms pool the reads come from. An
    //! uplink holds at most two pool buffers at once, its read and the frame the accumulator cuts from it, and
    //! both are back before it returns; the downlink holds none between pump rounds, since the framer's buffer
    //! comes back within the send. The worst case is 2 of ComFprimeConfig::BuffMgr::commsBuffCount, so the
    //! margin is commsBuffCount - 2, however busy the downlink.
    static constexpr FwSizeType READ_BYTES = ComFprimeConfig::BuffMgr::commsBuffSize;

    explicit GroundLink(const char* compName);

    //! Hands the ground's bytes to the com stub as a byte-stream driver hands what it reads: in reads of at
    //! most READ_BYTES bytes, oldest first, each in a buffer from the comms pool, which the com stub returns
    //! before the next read. A frame may span reads, and a read may hold several frames.
    void uplink(const U8* bytes, FwSizeType size);

    //! Signals the com stub that the radio is ready, as a ByteStream driver does when its link comes up.
    void start();

    //! The bytes of the frames downlinked since the last clear, back to back, oldest first.
    Fw::ConstByteArray downlinked() const { return Fw::ConstByteArray(this->m_downlink.getElements(), this->m_bytes); }

    //! Empties the downlink.
    void clearDownlink() { this->m_bytes = 0; }

  private:
    Drv::ByteStreamStatus send_handler(FwIndexType portNum, Fw::Buffer& sendBuffer) override;
    void recvReturnIn_handler(FwIndexType portNum, Fw::Buffer& buffer) override;

    //! Room for one frame, the largest the framer makes. ComQueue sends at most one packet per message it
    //! handles, a task handles one message per cooperative round, and the pins drain after every round, so
    //! the worst case is one frame and the margin none; one more asserts.
    static constexpr FwSizeType BYTES =
        static_cast<FwSizeType>(Svc::FprimeProtocol::FrameHeader::SERIALIZED_SIZE + FW_COM_BUFFER_MAX_SIZE +
                                Svc::FprimeProtocol::FrameTrailer::SERIALIZED_SIZE);

    Fw::Array<U8, BYTES> m_downlink{};
    FwSizeType m_bytes = 0;
};

}  // namespace Cdh

#endif
