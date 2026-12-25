// Ends the process on an F´ assert in `_sim_task`, as the deployment's fatal route does: with no hook registered, F´'s
// default handler reports the assert and returns once NDEBUG has compiled its assert(false) away. A library of its own,
// built without RTTI as Fw::AssertHook is: `_sim_task`'s pybind11 compile, with RTTI, would need its type_info.
#include <cstdlib>

#include "Fw/Types/Assert.hpp"

namespace {

class AbortingHook final : public Fw::AssertHook {
  public:
    void doAssert() override { std::abort(); }
};

AbortingHook g_hook;

}  // namespace

//! Registers the hook that ends the process on an F´ assert.
void abortOnAssert() {
    g_hook.registerHook();
}
