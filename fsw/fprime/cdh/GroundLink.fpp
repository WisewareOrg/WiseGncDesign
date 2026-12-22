module Cdh {

  @ The radio driver stand-in on the downlink: takes F´'s framed bytes within the step and holds them for the lab's
  @ receiver. Until the uplink flies F´'s comm stack it also hands the ground's commands to the dispatcher.
  passive component GroundLink {
    @ Command packets to the dispatcher
    output port cmdOut: Fw.Com
    @ Each command's response, by the ground's context
    sync input port cmdResponseIn: Fw.CmdResponse
    @ Framed bytes from the com stub, sent synchronously
    guarded input port $send: Drv.ByteStreamSend
    @ The radio's ready signal, sent once when it starts
    output port ready: Drv.ByteStreamReady
  }

}
