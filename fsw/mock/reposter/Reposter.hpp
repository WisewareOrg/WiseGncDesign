// A test mock that keeps its own queue busy: each schedIn starts a chain of messages, each posting the next.
#ifndef MOCKGNC_REPOSTER_HPP
#define MOCKGNC_REPOSTER_HPP

#include "fsw/mock/reposter/ReposterComponentAc.hpp"

namespace MockGnc {

class Reposter final : public ReposterComponentBase {
  public:
    explicit Reposter(const char* compName);

  private:
    //! Dispatches the chain's first message, and posts the next unless the chain is done.
    void schedIn_handler(FwIndexType portNum, U32 context) override;

    //! Dispatches the chain's next message, and posts the next unless the chain is done.
    void again_internalInterfaceHandler() override;

    //! Sets the length of each later chain.
    void chain_cmdHandler(FwOpcodeType opCode, U32 cmdSeq, U32 length) override;

    //! Counts the message just dispatched off `m_left`, and posts the chain's next unless it was the last.
    void repostUnlessDone();

    U32 m_length = 0;
    //! The chain's messages left to dispatch, the one being dispatched included.
    U32 m_left = 0;
};

}  // namespace MockGnc

#endif
