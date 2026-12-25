"""The F´ ground station: the F´ build's radio edge, the only F´ packet codec in the repository.

It does a ground data system's job against the deployment's pins: commands go up as F´ frames of
fprime-gds's command packets, each command's response is read from the dispatcher's events, as
fprime-gds's `send_and_assert_command` reads completion, and telemetry comes down as F´'s frames, which
fprime-gds's deframer unframes into telemetry packets and `decode` turns into values in one batch per
channel. The packets also carry events, as log packets, which `decode` skips.
"""

import contextlib
import functools
import io
import json
from collections import defaultdict, deque
from collections.abc import Collection, Mapping, Sequence
from typing import Any, Protocol, cast, runtime_checkable

import numpy as np
from fprime_gds.common.communication.framing import FpFramerDeframer, TcpServerFramerDeframer
from fprime_gds.common.data_types.cmd_data import CmdData
from fprime_gds.common.decoders.event_decoder import EventDecoder
from fprime_gds.common.encoders.cmd_encoder import CmdEncoder
from fprime_gds.common.models.dictionaries import Dictionaries

from fsw.codegen.dictionary import ChannelWrites, Dictionary, EventRecord, unqualified

__all__ = ["FprimeStation", "Pins", "TickingPins"]

_TIME_U32_SIZE = 4
"""Bytes of one U32 of an `Fw.TimeValue`, its seconds or its microseconds."""
_SECONDS_AND_MICROSECONDS_SIZE = 2 * _TIME_U32_SIZE
"""Bytes of an `Fw.TimeValue`'s seconds and microseconds, which end every entry's header."""
_STRING = -1
"""A string channel's value size in `_value_sizes`: its size is read from the entry."""
_DISPATCHER = "CdhCore.cmdDisp"
"""The command dispatcher's instance, as the dictionary names it."""
_ENDS: dict[str, str | None] = {"InvalidCommand": "INVALID_OPCODE", "OpCodeCompleted": "OK", "OpCodeError": None}
"""The dispatcher's end events, with the response each gives; `None` for the one that carries its response."""


class Pins(Protocol):
    """The deployment's pins, as the station uses them."""

    def uplink(self, frames: bytes) -> None:
        """Hands framed command bytes to the deployment's radio.

        Args:
            frames: the frames.
        """
        ...

    def telemetry(self) -> bytes:
        """The deployment's downlink since the last call, raw.

        Returns:
            The bytes.
        """
        ...


@runtime_checkable
class TickingPins(Pins, Protocol):
    """Pins that also give the period the deployment ticks at, as `lab.Adapter` does.

    Attributes:
        period_s: s, the period.
    """

    period_s: float


class FprimeStation:
    """The ground's radio edge to an F´ deployment, through the deployment's pins.

    The event codec is fprime-gds's `EventDecoder`, which the station loads from the dictionary's file
    into fprime-gds's process-wide configuration, as `ground.parameters` does for parameters. That
    configuration holds the event id, time and string-prefix widths fprime-gds reads at every decode, so
    a station decodes with the widths of whichever dictionary any station or `ground.parameters` loaded
    last; `events` checks each log packet decodes to one whole event for that reason. What the load prints is
    discarded.

    Each of the dispatcher's end events answers the oldest unanswered command of its opcode, as fprime-gds
    pairs a command with its events. That binding is exact because the pins raise when any Os queue reaches
    its depth, before F´ could drop a command or event the station sent, and because `ComQueue`'s internal
    queues, which the pins cannot see, hold more than a frame within the operating limits puts on them. The
    pairing and the operating limits are in `fsw/README.md`.

    Attributes:
        dictionary: the deployment's dictionary.
    """

    dictionary: Dictionary

    def __init__(self, fsw: Pins, dictionary: Dictionary) -> None:
        """Holds the deployment's pins and reads the packet's types from its dictionary.

        Loads the dictionary into fprime-gds's process-wide configuration, which replaces what an
        earlier load set.

        Args:
            fsw: the pins: anything with the extension's `uplink` and `telemetry`,
                such as a copy of the extension or `lab.Adapter`, which also gives `period_s`.
            dictionary: the deployment's dictionary.
        """
        self._fsw = fsw
        self._framing = FpFramerDeframer()
        self.dictionary = dictionary
        self._descriptor = dictionary.type("FwPacketDescriptorType")
        apids = dictionary.type("ComCfg.Apid").constants
        assert apids is not None, "`ComCfg.Apid` is an enum"
        self._apids = apids
        self._telem_descriptor = apids["FW_PACKET_TELEM"]
        self._log_descriptor = apids["FW_PACKET_LOG"]
        sized = {c.id: c.type.dtype.itemsize for c in dictionary.channels_by_id.values()}
        self._strings = {c.id: c for c in dictionary.strings.values()}
        sized |= dict.fromkeys(self._strings, _STRING)
        self._ids = np.array(sorted(sized))
        self._value_sizes = np.array([sized[cid] for cid in sorted(sized)])
        self._size_prefix = dictionary.type("FwSizeStoreType").dtype.itemsize
        self._id_type = dictionary.type("FwChanIdType")
        id_size = self._id_type.dtype.itemsize
        time_base_and_context = sum(
            dictionary.type(t).dtype.itemsize for t in ("FwTimeBaseStoreType", "FwTimeContextStoreType")
        )
        self._entry_header = id_size + time_base_and_context + _SECONDS_AND_MICROSECONDS_SIZE
        self._seconds_at = self._entry_header - _SECONDS_AND_MICROSECONDS_SIZE
        self._event_id_size = dictionary.type("FwEventIdType").dtype.itemsize
        self._time_size = time_base_and_context + _SECONDS_AND_MICROSECONDS_SIZE
        with contextlib.redirect_stdout(io.StringIO()):
            loaded = Dictionaries.load_dictionaries_into_config(str(dictionary.path))
        self._events = EventDecoder(loaded.event_id)
        self._templates = loaded.command_id
        self._encoder = CmdEncoder()
        self._gds_header = TcpServerFramerDeframer()
        self._event_names = loaded.event_name
        self._pending: defaultdict[int, deque[int]] = defaultdict(deque)
        self._answered: list[tuple[int, str, str | None]] = []
        self._held: list[tuple[bytes, bytes]] = []

    @functools.cached_property
    def _ends(self) -> dict[int, str]:
        """The dispatcher's end events by id, resolved at the first drain that carries an event.

        A name the dictionary lacks raises the lookup's `KeyError`, naming it. A dictionary without the
        dispatcher serves the codec (`encode_command`, `decode`, `events`) and never resolves them.

        Returns:
            Each of the end events' names by its event id.
        """
        return {self._event_names[f"{_DISPATCHER}.{name}"].get_id(): name for name in _ENDS}

    @property
    def period_s(self) -> float:
        """s, the period the deployment ticks at, as its pins give it.

        Returns:
            The pins' `period_s`.
        """
        assert isinstance(self._fsw, TickingPins), "the pins give no period"
        return self._fsw.period_s

    def encode_command(self, name: str, args: Mapping[str, Any]) -> bytes:
        """A command packet.

        A name the dictionary lacks raises `KeyError`, as `Dictionary.command` does, and so does a
        missing argument. Nothing else is caught: fprime-gds's encoder takes every value
        `Dictionary.arguments` passes.

        Args:
            name: `<instance>.<command>`.
            args: the arguments by parameter name.

        Returns:
            The packet, as fprime-gds's `CmdEncoder` writes it: a `FwPacketDescriptorType` holding
            `FW_PACKET_COMMAND`, a `FwOpcodeType`, then the arguments in order.
        """
        command = self.dictionary.command(name)
        template = self._templates[command.opcode]
        values = [
            json.dumps(args[param].tolist()) if isinstance(args[param], np.ndarray) else args[param]
            for param in command.params
        ]
        data = CmdData(tuple(values), template)
        # strips the ground socket's header, as fprime-gds's uplinker does
        packet, _, _ = self._gds_header.deframe(self._encoder.encode_api(data))
        return packet

    def uplink(self, name: str, args: Mapping[str, Any], context: int) -> None:
        """Sends a command up as F´ frames; the dispatcher runs it at the next tick.

        Args:
            name: `<instance>.<command>`.
            args: the arguments by parameter name, in the command's types.
            context: the ground's number for the command, returned with its response.
        """
        packet = self.encode_command(name, args)
        self._pending[self.dictionary.command(name).opcode].append(context)
        self._fsw.uplink(self._framing.frame(packet))

    def responses(self) -> list[tuple[int, str, str | None]]:
        """The command responses since the last call, oldest first.

        A command F´ discards before running it is never answered.

        Returns:
            `(context, response, None)`: the response the dispatcher gave that command, a name of
            `Fw.CmdResponse`; F´ gives no reason with it.
        """
        self._drain()
        answered, self._answered = self._answered, []
        return answered

    def telemetry(self) -> tuple[bytes, bytes]:
        """The deployment's downlink since the last call, deframed.

        Returns:
            The packets back to back, oldest first, and each packet's size as native U32. A downlink
            that does not deframe whole raises `ValueError`, naming the bytes left over and the bytes
            discarded.
        """
        self._drain()
        held, self._held = self._held, []
        return b"".join(data for data, _ in held), b"".join(sizes for _, sizes in held)

    def _drain(self) -> None:
        """Takes the pins' downlink, holds it for `telemetry` and answers the commands its events end.

        Raises:
            ValueError: when the downlink does not deframe whole, naming the bytes left over and the bytes
                discarded.
        """
        downlink = self._fsw.telemetry()
        # fprime-gds annotates bytes but re-slices data per frame; a memoryview's slices copy nothing,
        # so the deframe is linear.
        packets, leftover, discarded = self._framing.deframe_all(cast("bytes", memoryview(downlink)), no_copy=True)
        if leftover or discarded:
            raise ValueError(
                f"the drain does not deframe whole: {len(leftover)} bytes left over, {len(discarded)} discarded"
            )
        drained = (b"".join(packets), np.array([len(packet) for packet in packets], np.uint32).tobytes())
        self._held.append(drained)
        for event in self._decoded([drained]):
            end = self._ends.get(event.id)
            if end is None:
                continue
            opcode = event.args[0].val
            pending = self._pending.get(opcode)
            if not pending:
                continue
            response = _ENDS[end] or str(event.args[1].val)
            self._answered.append((pending.popleft(), response, None))

    def decode(
        self, downlinks: Sequence[tuple[bytes, bytes]], names: Collection[str] | None = None
    ) -> dict[str, ChannelWrites]:
        """Downlinks as each channel's values, every channel decoded in one batch.

        Each telemetry packet is an F´ `TlmPacket`: a `FwPacketDescriptorType` holding `FW_PACKET_TELEM`,
        then entries of a `FwChanIdType`, an `Fw.TimeValue` (time base, time context, seconds and
        microseconds) and the value's bytes, whose size the channel's type gives, or for a string a length
        prefix and its text. Every entry is kept, in the order downlinked. Log packets are skipped: they
        are events, not telemetry.

        Bytes that are not `TlmPacket`s raise `ValueError` naming the packet or the channel: a packet
        whose descriptor is neither `FW_PACKET_TELEM` nor `FW_PACKET_LOG`, an entry whose channel ID is not
        in the dictionary or is an F´ subtopology's struct channel the dictionary does not code, and a
        packet cut short.

        Args:
            downlinks: as `telemetry` gave them, oldest first.
            names: the channels to decode, `<instance>.<channel>`; every channel when `None`.

        Returns:
            For each channel downlinked, `<instance>.<channel>` to its `ChannelWrites`: F´ time tags in
            ns as int64, oldest first, and values, as `Channel.from_raw` gives them.
        """
        data, starts, ends, descriptors = self._route(downlinks)
        head = self._descriptor.dtype.itemsize
        # A log packet's cursor starts at its end, so `_entries` reads none of it and names packets by
        # their index among all downlinked packets.
        cursors = np.where(descriptors == self._telem_descriptor, starts + head, ends)
        position, chan = self._entries(data, cursors, ends)
        if not position.size:
            return {}
        if names is not None:
            wanted = np.isin(chan, [self.dictionary.telemetry_channel(name).id for name in names])
            position, chan = position[wanted], chan[wanted]
        seconds = _be_uint(data, position + self._seconds_at, _TIME_U32_SIZE)
        useconds = _be_uint(data, position + self._seconds_at + _TIME_U32_SIZE, _TIME_U32_SIZE)
        t_ns = seconds * 1_000_000_000 + useconds * 1_000
        unique, first = np.unique(chan, return_index=True)
        decoded = {}
        for cid in unique[np.argsort(first)].tolist():
            mine = chan == cid
            if cid in self._strings:
                string = self._strings[cid]
                decoded[string.name] = ChannelWrites(t_ns[mine], string.from_raw(self._texts(data, position[mine])))
                continue
            channel = self.dictionary.channels_by_id[cid]
            size = channel.type.dtype.itemsize
            value_bytes = data[(position[mine] + self._entry_header)[:, None] + np.arange(size)]
            raw = np.frombuffer(np.ascontiguousarray(value_bytes).tobytes(), channel.type.dtype)
            decoded[channel.name] = ChannelWrites(t_ns[mine], channel.from_raw(raw))
        return decoded

    def events(self, downlinks: Sequence[tuple[bytes, bytes]]) -> list[EventRecord]:
        """The events of downlinks, decoded by fprime-gds, oldest first.

        Each log packet is one `FW_PACKET_LOG` descriptor and one event: its id, its time tag and its
        arguments. Telemetry packets are skipped.

        Args:
            downlinks: as `telemetry` gave them, oldest first.

        Returns:
            Each event with its flight software time tag, its name `<instance>.<event>`, its severity
            and its display text. A packet fprime-gds cannot decode as an event, or that is not exactly
            one whole event (none decoded, more than one, or bytes left over or missing against the
            widths the dictionary gives), raises `ValueError` naming the packet.
        """
        records = []
        for event in self._decoded(downlinks):
            t_ns = event.time.seconds * 1_000_000_000 + event.time.useconds * 1_000
            name = unqualified(event.template.get_full_name())
            records.append(EventRecord(t_ns, name, event.get_severity().name, event.get_display_text()))
        return records

    def _decoded(self, downlinks: Sequence[tuple[bytes, bytes]]) -> list[Any]:
        """The events of downlinks, as fprime-gds decodes them, oldest first.

        Args:
            downlinks: as `telemetry` gave them, oldest first.

        Returns:
            One fprime-gds `EventData` per log packet.

        Raises:
            ValueError: as `events` does.
        """
        data, starts, ends, descriptors = self._route(downlinks)
        head = self._descriptor.dtype.itemsize
        decoded = []
        for index in np.flatnonzero(descriptors == self._log_descriptor).tolist():
            body = data[starts[index] + head : ends[index]].tobytes()
            try:
                found = self._events.decode_api(body)
            except Exception as error:
                raise ValueError(f"downlinked packet {index} is not a decodable event: {error}") from error
            consumed = (
                self._event_id_size + self._time_size + sum(arg.getSize() for arg in found[0].args) if found else 0
            )
            if len(found) != 1 or consumed != len(body):
                raise ValueError(
                    f"downlinked packet {index} is not one whole event: {len(found)} decoded, "
                    f"{consumed} of {len(body)} bytes"
                )
            decoded.append(found[0])
        return decoded

    def _route(self, downlinks: Sequence[tuple[bytes, bytes]]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Every packet of the downlinks, with where it lies and its descriptor.

        The packets are dispatched here by descriptor, not by fprime-gds's `Distributor`, which logs and
        swallows a decoding error and abandons the rest of a batch at a descriptor it has no decoder
        for, so a failure would not surface.

        Args:
            downlinks: as `telemetry` gave them, oldest first.

        Returns:
            Every packet's bytes back to back, where each packet starts and ends in them, and each
            packet's descriptor, all empty when there are no downlinks.

        Raises:
            ValueError: naming the packet, when one is cut short in its descriptor or its descriptor is
                neither `FW_PACKET_TELEM` nor `FW_PACKET_LOG`.
        """
        sizes = []
        for _, packet_sizes in downlinks:
            sizes.append(np.frombuffer(packet_sizes, np.uint32).astype(np.int64))
        if not sizes:
            empty = np.empty(0, np.int64)
            return np.empty(0, np.uint8), empty, empty, empty
        sizes = np.concatenate(sizes)
        data = np.frombuffer(b"".join(packets for packets, _ in downlinks), np.uint8)
        ends = np.cumsum(sizes)
        starts = ends - sizes
        self._refuse_cut_short(sizes < self._descriptor.dtype.itemsize)
        descriptors = _be_uint(data, starts, self._descriptor.dtype.itemsize)
        wrong = np.flatnonzero((descriptors != self._telem_descriptor) & (descriptors != self._log_descriptor))
        if wrong.size:
            found = int(descriptors[wrong[0]])
            name = next((n for n, value in self._apids.items() if value == found), found)
            raise ValueError(f"downlinked packet {wrong[0]} is {name}, not FW_PACKET_TELEM or FW_PACKET_LOG")
        return data, starts, ends, descriptors

    def _entries(self, data: np.ndarray, cursors: np.ndarray, ends: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Where each entry of the packets starts and which channel it holds, in downlink order.

        Round k reads every packet's k-th entry together, so no entry is read on its own.

        Args:
            data: every packet's bytes, back to back.
            cursors: where each packet's first entry starts; advanced in place, so consumed.
            ends: where each packet ends.

        Returns:
            Each entry's offset and its channel ID, oldest first.

        Raises:
            ValueError: for an entry whose channel ID is not in the dictionary or is an uncoded channel's,
                or that overruns its packet, naming the packet.
        """
        positions, ids = [], []
        id_size = self._id_type.dtype.itemsize
        while True:
            live = cursors < ends
            if not live.any():
                break
            at = cursors[live]
            self._refuse_cut_short(at + id_size > ends[live], live)
            entry_ids = _be_uint(data, at, id_size)
            known = np.searchsorted(self._ids, entry_ids)
            unknown = (known >= self._ids.size) | (self._ids[np.minimum(known, self._ids.size - 1)] != entry_ids)
            if unknown.any():
                packet = np.flatnonzero(live)[unknown][0]
                uncoded = self.dictionary.uncoded.get(int(entry_ids[unknown][0]))
                if uncoded is not None:
                    raise ValueError(f"downlinked packet {packet} holds channel {uncoded}, which is not coded")
                raise ValueError(
                    f"downlinked packet {packet} holds channel ID {entry_ids[unknown][0]:#x}, not in the dictionary"
                )
            sizes = self._value_sizes[known]
            text = sizes == _STRING
            if text.any():
                prefixed = at[text] + self._entry_header + self._size_prefix
                holding_text = live.copy()
                holding_text[live] = text
                self._refuse_cut_short(prefixed > ends[holding_text], holding_text)
                sizes[text] = self._size_prefix + _be_uint(data, prefixed - self._size_prefix, self._size_prefix)
            after = at + self._entry_header + sizes
            self._refuse_cut_short(after > ends[live], live)
            positions.append(at)
            ids.append(entry_ids)
            cursors[live] = after
        if not positions:
            return np.empty(0, np.int64), np.empty(0, np.int64)
        position, chan = np.concatenate(positions), np.concatenate(ids)
        order = np.argsort(position, kind="stable")
        return position[order], chan[order]

    def _texts(self, data: np.ndarray, position: np.ndarray) -> list[bytes]:
        """The bytes of each string entry's text, without its length prefix.

        Args:
            data: every packet's bytes, back to back.
            position: where each entry starts.

        Returns:
            The text of each entry.
        """
        starts = position + self._entry_header + self._size_prefix
        lengths = _be_uint(data, starts - self._size_prefix, self._size_prefix)
        return [
            data[start : start + length].tobytes()
            for start, length in zip(starts.tolist(), lengths.tolist(), strict=True)
        ]

    @staticmethod
    def _refuse_cut_short(cut: np.ndarray, live: np.ndarray | None = None) -> None:
        """Raises for the first packet an entry or its descriptor overruns.

        Args:
            cut: for each packet, or each of those `live`, whether it is cut short.
            live: which packets `cut` covers; every packet when `None`.

        Raises:
            ValueError: naming the packet.
        """
        if cut.any():
            packets = np.flatnonzero(cut) if live is None else np.flatnonzero(live)[cut]
            raise ValueError(f"downlinked packet {packets[0]} is cut short")


def _be_uint(data: np.ndarray, at: np.ndarray, size: int) -> np.ndarray:
    """The big-endian unsigned integer of `size` bytes at each offset.

    Args:
        data: the bytes.
        at: each integer's offset.
        size: its width in bytes, 1, 2, 4 or 8.

    Returns:
        (N,) int64.
    """
    return np.ascontiguousarray(data[at[:, None] + np.arange(size)]).view(f">u{size}").ravel().astype(np.int64)
