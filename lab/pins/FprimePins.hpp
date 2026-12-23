// The pins' half that meets the flight software, in plain types. Unlike flight code, which builds with -fno-exceptions,
// it builds with -fexceptions, so the pins can raise their refusals in Python.
#ifndef LAB_PINS_FPRIMEPINS_HPP
#define LAB_PINS_FPRIMEPINS_HPP

#include <string>
#include <vector>

#include "Fw/FPrimeBasicTypes.h"

namespace Pins {

//! The pins of the same names, whose docstrings say what they do; a bad argument throws as it raises in Python.
void boot(const std::string& prm_path, const std::vector<FwPrmIdType>& parameter_ids);
//! Hands bytes to the radio as the ground's radio sends them.
void uplink(const U8* bytes, FwSizeType size);
U8* receiveBuffer(FwIndexType port, FwSizeType size);
const U8* transmitBuffer(FwIndexType port, FwSizeType size);
U32 step(U64 t_ns);

//! The bytes downlinked since the last take, oldest first, as the radio carries them.
std::vector<U8> takeTelemetry();

}  // namespace Pins

#endif
