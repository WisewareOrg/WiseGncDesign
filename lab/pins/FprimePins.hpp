// The pins' half that meets the flight software, in plain types. Unlike flight code, which builds with -fno-exceptions,
// it builds with -fexceptions, so the assert hook can raise in Python.
#ifndef LAB_PINS_FPRIMEPINS_HPP
#define LAB_PINS_FPRIMEPINS_HPP

#include <string>
#include <vector>

#include "Fw/FPrimeBasicTypes.h"

namespace Pins {

//! One command's response: the ground's context and the Fw::CmdResponse value.
struct Response {
    U32 context;
    I32 response;
};

//! The rounds pump() runs by default before it gives up on a queue.
int defaultRounds();

//! Raises an F´ assert in Python as a std::runtime_error carrying F´'s own text.
void registerAssertHook();

//! The pins of the same names, whose docstrings say what they do; a bad argument throws as it raises in Python.
void boot(const std::string& prm_path, const std::vector<FwPrmIdType>& parameter_ids);
void uplink(const U8* packet, FwSizeType size, U32 context);
U8* receiveBuffer(FwIndexType port, FwSizeType size);
const U8* transmitBuffer(FwIndexType port, FwSizeType size);
U32 step(U64 t_ns);
void pump(int rounds);

//! The packets downlinked since the last take, oldest first: back to back, and each one's size.
struct Telemetry {
    std::vector<U8> downlink;
    std::vector<U32> packetSizes;
};

//! Closes the packet being filled and takes every packet downlinked since the last take.
Telemetry takeTelemetry();

//! Takes the command responses since the last take, oldest first.
std::vector<Response> takeResponses();

//! SPIKE: max pump rounds (any pump), max post-tick rounds, most frames and bytes one drain held.
std::vector<long long> spikeStats();
void spikeTiming(bool on);
std::vector<std::pair<std::string, long long>> spikeTimes();

}  // namespace Pins

#endif
