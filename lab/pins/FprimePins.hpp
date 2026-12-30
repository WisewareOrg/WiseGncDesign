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
void uplink(const U8* bytes, FwSizeType size);
U8* receiveBuffer(FwIndexType port, FwSizeType size);
const U8* transmitBuffer(FwIndexType port, FwSizeType size);
U32 step(U64 t_ns);

//! The bytes downlinked since the last take, oldest first, as the radio carries them.
std::vector<U8> takeTelemetry();

//! Tears the topology down when boot set it up, as F´ tears a topology down before its objects are destroyed.
void powerOff();

}  // namespace Pins

#endif
