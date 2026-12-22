module Cdh {

  @ The ground's side of the deployment: commands up, responses and every telemetry write down, packed in telemetry packets
  passive component GroundLink {
    @ Command packets to the dispatcher
    output port cmdOut: Fw.Com
    @ Each command's response, by the ground's context
    sync input port cmdResponseIn: Fw.CmdResponse
    @ SPIKE: the radio driver stand-in: framed bytes from the com stub, kept for the lab's receiver
    sync input port drvSendIn: Drv.ByteStreamSend
    @ SPIKE: the radio driver's ready signal to the com stub
    output port drvReady: Drv.ByteStreamReady
  }

}
