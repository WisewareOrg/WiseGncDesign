// The ground's side of the deployment: commands up, responses and every telemetry write down, packed into
// F´'s telemetry packets.
#ifndef CDH_GROUNDLINK_HPP
#define CDH_GROUNDLINK_HPP

#include "Fw/DataStructures/Array.hpp"
#include "Fw/DataStructures/FifoQueue.hpp"
#include "Fw/Tlm/TlmPacket.hpp"
#include "Fw/Types/ConstByteArray.hpp"
#include "fsw/fprime/cdh/GroundLinkComponentAc.hpp"

namespace Cdh {

class GroundLink final : public GroundLinkComponentBase {
  public:
    //! The command responses one step can give, between drains: each is a command's. The worst case is the
    //! dispatcher's queue depth, since a command past it is dropped at the queue; a static_assert in the topology
    //! holds this at or above that depth, so the margin is none. One more asserts.
    static constexpr FwSizeType RESPONSES = 10;

    //! Room for the telemetry packets of a step, between drains, the drain's own included. One more asserts. The
    //! worst case is about one packet per step, under 512 bytes by the channel types; 32 is a round bound above it,
    //! about 16 KiB.
    static constexpr FwSizeType PACKETS = 32;

    //! One command's response: the ground's context and the Fw::CmdResponse value.
    struct Response {
        U32 context;
        I32 response;
    };

    explicit GroundLink(const char* compName);

    //! Sends one command packet to the dispatcher under the ground's context.
    void uplink(Fw::ComBuffer& packet, U32 context);

    //! Closes the packet being filled, so the downlink holds every write so far.
    void flush();

    //! The bytes of the packets downlinked since the last clear, back to back, oldest first.
    Fw::ConstByteArray downlinked() const { return Fw::ConstByteArray(this->m_downlink.getElements(), this->m_bytes); }

    //! Takes the size in bytes of the oldest downlinked packet whose size has not been taken, in the order of
    //! `downlinked`; FAILURE when none is left.
    Fw::Success dequeuePacketSize(U32& size) { return this->m_sizes.dequeue(size); }

    //! Empties the downlink, its bytes and the sizes not yet taken.
    void clearDownlink() {
        this->m_bytes = 0;
        this->m_sizes.clear();
    }

    //! Takes the oldest response not yet taken; FAILURE when none is left.
    Fw::Success dequeueResponse(Response& response) { return this->m_responses.dequeue(response); }

  private:
    void cmdResponseIn_handler(FwIndexType portNum, FwOpcodeType opCode, U32 cmdSeq,
                               const Fw::CmdResponse& response) override;
    void tlmIn_handler(FwIndexType portNum, FwChanIdType id, Fw::Time& timeTag, Fw::TlmBuffer& val) override;

    void resetPacket();

    Fw::TlmPacket m_packet{};
    //! The bytes of PACKETS packets, each at most a com buffer.
    static constexpr FwSizeType BYTES = PACKETS * FW_COM_BUFFER_MAX_SIZE;

    Fw::Array<U8, BYTES> m_downlink{};
    FwSizeType m_bytes = 0;
    Fw::FifoQueue<U32, PACKETS> m_sizes{};
    Fw::FifoQueue<Response, RESPONSES> m_responses{};
};

}  // namespace Cdh

#endif
