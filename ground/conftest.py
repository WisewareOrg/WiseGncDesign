"""What the ground's tests share: a packer of F´ downlinks, the `sends` procedures, and `GroundRun`."""

import json
from collections.abc import Callable, Coroutine, Mapping, Sequence
from typing import Any

import numpy as np
from fprime_gds.common.communication.framing import FpFramerDeframer

from fsw.codegen.dictionary import Dictionary, StringChannel, unqualified
from ground.procedures import Ground
from ground.radio_edge import RadioEdge

NS = 1_000_000_000
"""ns per s."""

Write = tuple[str, int, Any]
"""A telemetry write: `<instance>.<channel>`, its time tag in ns and its value."""


def sends(name: str, *, timeout_s: float = 5.0, **args: object) -> Callable[[Ground], Coroutine[Any, Any, None]]:
    """A procedure that only sends one command.

    Args:
        name: `<instance>.<command>`.
        timeout_s: s, how long `send` waits.
        **args: its arguments by parameter name.

    Returns:
        The procedure.
    """

    async def procedure(ground: Ground) -> None:
        """Sends the command.

        Args:
            ground: the ground running it.
        """
        await ground.send(name, timeout_s=timeout_s, **args)

    return procedure


def sends_noting_time(
    seen: list[float], *commands: tuple[str, Mapping[str, Any]]
) -> Callable[[Ground], Coroutine[Any, Any, None]]:
    """A procedure that sends each command in turn and notes the time after each is answered.

    Args:
        seen: where the procedure appends `ground.now_s` after each command.
        *commands: each command's `<instance>.<command>` and its arguments by parameter name; `timeout_s` is
            how long `send` waits.

    Returns:
        The procedure.
    """

    async def procedure(ground: Ground) -> None:
        """Sends the commands, noting the time after each.

        Args:
            ground: the ground running it.
        """
        for name, args in commands:
            await ground.send(name, **args)
            seen.append(ground.now_s)

    return procedure


class GroundRun:
    """A ground running a procedure on an edge, reset at t = 0 and run at the t = 0 tick.

    Attributes:
        ground: the ground.
    """

    ground: Ground

    def __init__(self, edge: RadioEdge, procedure: Callable[[Ground], Coroutine[Any, Any, None]]) -> None:
        """Makes the ground, resets it at t = 0 and runs its first tick.

        Args:
            edge: the radio edge.
            procedure: the procedure.
        """
        self.ground = Ground(procedure, edge, dict, lambda: None)
        self.ground.Reset(0)
        self.ground.UpdateState(0)

    def tick(self, *seconds: int) -> None:
        """Runs the ground at each whole second given.

        Args:
            *seconds: s, the ticks' times.
        """
        for t in seconds:
            self.ground.UpdateState(t * NS)


class TlmPacker:
    """Packs telemetry writes and events into the bytes a deployment downlinks, typed by a dictionary.

    Attributes:
        dictionary: the dictionary that types the packets' fields and their channels.
    """

    dictionary: Dictionary

    def __init__(self, dictionary: Dictionary) -> None:
        """Holds the dictionary.

        Args:
            dictionary: the dictionary that types the packets' fields and their channels.
        """
        self.dictionary = dictionary

    def packet(self, writes: Sequence[Write], descriptor: str | int = "FW_PACKET_TELEM") -> bytes:
        """An F´ `TlmPacket`, as the deployment's ground link downlinks it.

        Args:
            writes: each entry's channel name, time tag in ns (a whole number of microseconds) and value.
            descriptor: the `ComCfg.Apid` constant the packet's descriptor holds, or its number.

        Returns:
            A big-endian descriptor, then each entry's channel ID, `Fw.TimeValue` (time base,
            context, seconds, microseconds) and value bytes.
        """
        constants = self.dictionary.type("ComCfg.Apid").constants
        assert constants is not None, "`ComCfg.Apid` is an enum"
        number = constants[descriptor] if isinstance(descriptor, str) else descriptor
        packet = np.array(number, self.dictionary.type("FwPacketDescriptorType").dtype).tobytes()
        for name, t_ns, value in writes:
            seconds, remainder = divmod(t_ns, NS)
            channel = self.dictionary.telemetry_channel(name)
            if isinstance(channel, StringChannel):
                text = value.encode()
                value_bytes = np.array(len(text), self.dictionary.type("FwSizeStoreType").dtype).tobytes() + text
            else:
                value_bytes = np.asarray(value, dtype=channel.type.dtype.base).tobytes()
            packet += np.array(channel.id, self.dictionary.type("FwChanIdType").dtype).tobytes()
            packet += np.array(0, self.dictionary.type("FwTimeBaseStoreType").dtype).tobytes()
            packet += np.array(0, self.dictionary.type("FwTimeContextStoreType").dtype).tobytes()
            packet += np.array([seconds, remainder // 1000], ">u4").tobytes()
            packet += value_bytes
        return packet

    def event_packet(self, name: str, t_ns: int, args: Sequence[Any], event_id: int | None = None) -> bytes:
        """An F´ event packet, as the deployment's ground link downlinks it.

        The arguments are packed by numpy with the dictionary's Fw widths, not by fprime-gds.

        Args:
            name: `<instance>.<event>`.
            t_ns: the time tag in ns (a whole number of microseconds).
            args: the event's arguments, an enum by constant name.
            event_id: the ID to hold in place of the event's own.

        Returns:
            A big-endian `FW_PACKET_LOG` descriptor, the event's ID, `Fw.TimeValue` (time base,
            context, seconds, microseconds) and the arguments' bytes.
        """
        events = {unqualified(e["name"]): e for e in json.loads(self.dictionary.path.read_text())["events"]}
        event = events[name]
        packet = self.packet([], "FW_PACKET_LOG")
        number = event["id"] if event_id is None else event_id
        packet += np.array(number, self.dictionary.type("FwEventIdType").dtype).tobytes()
        seconds, remainder = divmod(t_ns, NS)
        packet += np.array(0, self.dictionary.type("FwTimeBaseStoreType").dtype).tobytes()
        packet += np.array(0, self.dictionary.type("FwTimeContextStoreType").dtype).tobytes()
        packet += np.array([seconds, remainder // 1000], ">u4").tobytes()
        for param, value in zip(event["formalParams"], args, strict=True):
            if param["type"]["kind"] == "string":
                text = value.encode()
                packet += np.array(len(text), self.dictionary.type("FwSizeStoreType").dtype).tobytes() + text
            else:
                packet += self.dictionary.type(param["type"]["name"]).serialized([value]).tobytes()
        return packet

    def downlink(self, packets: Sequence[bytes]) -> tuple[bytes, bytes]:
        """What `FprimeStation.telemetry` gives for these packets, the one place its form is built.

        Args:
            packets: each packet's bytes, oldest first.

        Returns:
            The packets back to back, and each packet's size as native U32.
        """
        return b"".join(packets), np.array([len(packet) for packet in packets], np.uint32).tobytes()

    def frames(self, packets: Sequence[bytes]) -> bytes:
        """The packets framed as the deployment's pins give them: one F´ frame each, back to back.

        Args:
            packets: each packet's bytes, oldest first.

        Returns:
            The frames, framed by fprime-gds's `FpFramerDeframer`, the library the station deframes with.
        """
        return b"".join(FpFramerDeframer().frame(packet) for packet in packets)

    def with_channel_id(self, packet: bytes, channel_id: int) -> bytes:
        """A packet of one entry with that entry's channel ID replaced.

        Args:
            packet: a packet of one entry.
            channel_id: the ID to hold.

        Returns:
            The packet, the same size.
        """
        head = len(self.packet([]))
        id_type = self.dictionary.type("FwChanIdType")
        return packet[:head] + np.array(channel_id, id_type.dtype).tobytes() + packet[head + id_type.dtype.itemsize :]
