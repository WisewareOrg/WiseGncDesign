// `_sim_task`'s half that meets F´, in plain types: built without RTTI, as F´ is, so the binding's RTTI, and the
// measured run's vptr checks on it, never need an F´ class's type_info.
#ifndef FSW_FPRIME_TESTING_SIMTASKPINS_HPP
#define FSW_FPRIME_TESTING_SIMTASKPINS_HPP

#include "Fw/FPrimeBasicTypes.h"

namespace SimTaskPins {

//! Registers an assert hook that ends the process, as the deployment's fatal route does: with none, F´'s default
//! handler reports an assert and returns once NDEBUG has compiled its assert(false) away.
void abortOnAssert();

//! Suspends a fresh SimTask through Os::TaskInterface, intentionally or not.
void suspend(bool intentional);

//! Resumes a fresh SimTask through Os::TaskInterface.
void resume();

//! Whether a fresh SimTask's Os::TaskInterface::getHandle gives a handle.
bool hasHandle();

//! A fresh SimTask's Os::TaskInterface::_delay of the interval, its status as an I32.
I32 delay(U32 seconds, U32 microseconds);

//! Os::TaskInterface::OP_OK, as an I32.
I32 opOk();

}  // namespace SimTaskPins

#endif
