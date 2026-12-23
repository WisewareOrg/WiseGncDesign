module Cdh {

  @ The radio driver stand-in: hands the ground's bytes to the com stub as a byte-stream driver hands what it reads,
  @ and holds each frame F´ downlinks for the lab's receiver
  passive component GroundLink {
    import Drv.ByteStreamDriver
    @ Receive buffers, from the comms pool
    output port allocate: Fw.BufferGet
    @ Receive buffers back to the comms pool
    output port deallocate: Fw.BufferSend
  }

}
