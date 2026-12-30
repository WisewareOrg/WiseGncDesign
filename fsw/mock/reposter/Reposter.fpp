module MockGnc {

  @ A test mock that keeps its own queue busy: each schedIn starts a chain of `length` messages on
  @ its queue, schedIn the first, each message reposting the next through `again` until `length`
  @ have been dispatched; 0 and 1 dispatch schedIn alone
  active component Reposter {

    @ Starts a chain
    async input port schedIn: Svc.Sched

    @ The chain's next message
    internal port again

    @ Command registration
    command reg port cmdRegOut

    @ Command input
    command recv port cmdIn

    @ Command responses
    command resp port cmdResponseOut

    @ Sets the length of each later chain
    sync command chain(length: U32)

  }

}
