module WiseFsw {

  instance simTime: Sim.SimTime base id 0x100
  @ The radio driver stand-in, which also hands the ground's commands to the dispatcher
  instance groundLink: Cdh.GroundLink base id 0x200 \
  {
    phase Fpp.ToCpp.Phases.startTasks """
    WiseFsw::groundLink.start();
    """
  }

  instance labBusDriver: Bus.LabBusDriver base id 0x300

  @ Health's rate group runs every healthDivider-th frame, the rate F´'s reference deployment runs health at
  constant healthDivider = 4

  @ Splits the base tick: the GNC first (CycleOut[0]), then the comm rate group (CycleOut[1]), each frame,
  @ then health's rate group (CycleOut[2]) every healthDivider-th frame
  instance frameDriver: Svc.RateGroupDriver base id 0x800 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    WiseFsw::frameDriver.configure(Svc::RateGroupDriver::DividerSet{{{1, 0}, {1, 0}, {WiseFsw::healthDivider, 0}}});
    """
  }

  @ The comm rate group: sends the frame's telemetry down and runs the comm stack's schedule, after the GNC
  instance commRateGroup: Svc.PassiveRateGroup base id 0x900 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    WiseFsw::commRateGroup.configure(Svc::PassiveRateGroup::ContextArray(0));
    """
  }

  @ Health's rate group: runs CdhCore's health, which pings the active components
  instance healthRateGroup: Svc.PassiveRateGroup base id 0xA00 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    WiseFsw::healthRateGroup.configure(Svc::PassiveRateGroup::ContextArray(0));
    """
  }

  @ Loads the case's parameter file at boot; its sandbox is the file's directory
  instance prmDb: Svc.PrmDb base id 0x600 queue size 10 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    WiseFsw::prmDb.configure(state.prmPath);
    WiseFsw::prmDb.configureSandbox(state.prmDirectory);
    """
    phase Fpp.ToCpp.Phases.readParameters """
    WiseFsw::prmDb.readParamFile();
    """
  }

  @ The CDH: each sensor's bus struct converted to the GNC's struct, and each actuator's GNC struct
  @ to its bus struct; its implementation is generated into the build directory
  instance cdh: Cdh.BusConverter base id 0x700 at "../cdh/BusConverter.hpp"

}
