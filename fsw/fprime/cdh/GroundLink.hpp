// The ground's side of the deployment: commands up, responses and F´'s framed telemetry down, as a radio
// driver carries them.
#ifndef CDH_GROUNDLINK_HPP
#define CDH_GROUNDLINK_HPP

#include "Fw/DataStructures/Array.hpp"
#include "Fw/DataStructures/FifoQueue.hpp"
#include "Fw/Types/ConstByteArray.hpp"
#include "Svc/FprimeProtocol/FrameHeaderSerializableAc.hpp"
#include "Svc/FprimeProtocol/FrameTrailerSerializableAc.hpp"
#include "fsw/fprime/cdh/GroundLinkComponentAc.hpp"

namespace Cdh {

class GroundLink final : public GroundLinkComponentBase {
  public:
    //! The command responses one step can give, between drains: each is a command's. The worst case is the
    //! dispatcher's queue depth, since a command past it is dropped at the queue; a static_assert in the topology
    //! holds this at or above that depth, so the margin is none. One more asserts.
    static constexpr FwSizeType RESPONSES = 10;

    //! Room, in largest frames, for the bytes of a step, between drains. A frame past it asserts. A step's frames are
    //! its packets, about one, and the first frame's channels fit a few. 32 is a round bound above it.
    static constexpr FwSizeType FRAMES = 32;

    //! One command's response: the ground's context and the Fw::CmdResponse value.
    struct Response {
        U32 context;
        I32 response;
    };

    explicit GroundLink(const char* compName);

    //! Sends one command packet to the dispatcher under the ground's context.
    void uplink(Fw::ComBuffer& packet, U32 context);

    //! Signals the com stub that the radio is ready, as a ByteStream driver does when its link comes up.
    void start();

    //! The bytes of the frames downlinked since the last clear, back to back, oldest first.
    Fw::ConstByteArray downlinked() const { return Fw::ConstByteArray(this->m_downlink.getElements(), this->m_bytes); }

    //! Empties the downlink.
    void clearDownlink() { this->m_bytes = 0; }

    //! Takes the oldest response not yet taken; FAILURE when none is left.
    Fw::Success dequeueResponse(Response& response) { return this->m_responses.dequeue(response); }

  private:
    void cmdResponseIn_handler(FwIndexType portNum, FwOpcodeType opCode, U32 cmdSeq,
                               const Fw::CmdResponse& response) override;
    Drv::ByteStreamStatus send_handler(FwIndexType portNum, Fw::Buffer& sendBuffer) override;

    //! The bytes of FRAMES frames, each at most the largest the framer makes.
    static constexpr FwSizeType BYTES =
        FRAMES * static_cast<FwSizeType>(Svc::FprimeProtocol::FrameHeader::SERIALIZED_SIZE + FW_COM_BUFFER_MAX_SIZE +
                                         Svc::FprimeProtocol::FrameTrailer::SERIALIZED_SIZE);

    Fw::Array<U8, BYTES> m_downlink{};
    FwSizeType m_bytes = 0;
    Fw::FifoQueue<Response, RESPONSES> m_responses{};
};

}  // namespace Cdh

#endif
