// `_cooperative`'s half that meets F´, in plain types: built without RTTI, as F´ is, so the binding's RTTI, and the
// measured run's vptr checks on it, never need an F´ class's type_info.
#ifndef FSW_FPRIME_TESTING_COOPERATIVEPINS_HPP
#define FSW_FPRIME_TESTING_COOPERATIVEPINS_HPP

#include <memory>
#include <string>
#include <vector>

#include "Fw/FPrimeBasicTypes.h"

namespace CooperativePins {

//! An F´ assert the module's hook reported: the file and the line that asserted.
struct Asserted {
    std::string file;
    FwSizeType line;
};

//! Registers a hook that records each F´ assert and returns, as F´'s route does before connectComponents in a build
//! with NDEBUG, where registerQueue runs.
void recordAsserts();

//! Sim::Cooperative::CAPACITY.
FwSizeType capacity();

//! A fresh Sim::Cooperative, and the queues and tasks it is handed, kept alive with it.
class Cooperative {
  public:
    Cooperative();
    ~Cooperative();
    //! Creates a queue of the name and registers it; returns the asserts the registration reported.
    std::vector<Asserted> registerQueue(const std::string& name);
    //! Starts a task of the name and adds it; returns the asserts the addition reported.
    std::vector<Asserted> addTask(const std::string& name);

  private:
    struct State;
    std::unique_ptr<State> m_state;
};

}  // namespace CooperativePins

#endif
