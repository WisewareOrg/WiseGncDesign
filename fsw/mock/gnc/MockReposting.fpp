module MockReposting {

  @ s, the base tick's period
  constant tickPeriod = 1.0

  @ The ticks per run of the reposting rate group, and the tick of each period it runs on: the
  @ second, fourth and so on, so the tick that answers a chain command runs no chain, whichever
  @ pump of its step the command lands in
  constant repostingDivider = 2
  constant repostingOffset = 1

  instance rateGroupDriver: Svc.RateGroupDriver base id 0x7400 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    MockReposting::rateGroupDriver.configure(Svc::RateGroupDriver::DividerSet{
        {{MockReposting::repostingDivider, MockReposting::repostingOffset}, {0, 0}, {0, 0}}});
    """
  }

  instance repostingRateGroup: Svc.PassiveRateGroup base id 0x7500 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    MockReposting::repostingRateGroup.configure(Svc::PassiveRateGroup::ContextArray(0));
    """
  }

  @ Holds one message, the chain's next, and one more, so the pins' full-queue check does not name
  @ it before their drain check
  instance reposter: MockGnc.Reposter base id 0x7600 queue size 2

  @ The test mock flown by the F´ build only, whose chains hold the pins' drain to its limit: it
  @ takes no role
  topology Gnc {

    instance rateGroupDriver
    instance repostingRateGroup
    instance reposter

    connections RateGroups {
      rateGroupDriver.CycleOut[0] -> repostingRateGroup.CycleIn
      repostingRateGroup.RateGroupMemberOut[0] -> reposter.schedIn
    }

    @ The base tick
    port tickIn = rateGroupDriver.CycleIn

  }

}
