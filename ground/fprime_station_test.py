"""The F´ ground station: names to command packets, and telemetry bytes to values.

The codec runs against a mock component's dictionary, generated from FPP alone. The packets that
reach the deployment crafted or malformed are made from F´'s own `cmdDisp.CMD_TEST_CMD_1`, which
every deployment has; they need the deployment `just fsw` builds, and skip without it. What every
build decodes alike is `radio_edge_test.py`'s; this file holds the station's packet layout, its
refusals and how it answers each command.
"""

import json
import struct
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple, cast

import numpy as np
import pytest

from conftest import FIRST, WiredCopy
from fsw.codegen.dictionary import Dictionary, EventRecord, unqualified
from fsw.mock import ARGS
from ground.conftest import NS, TlmPacker
from ground.fprime_station import FprimeStation, Pins
from lab import dictionary_path

TEST_COMMAND = "cmdDisp.CMD_TEST_CMD_1"
"""F´'s CommandDispatcher's test command, which takes arguments, in every deployment."""

NO_OP = "cmdDisp.CMD_NO_OP"
"""F´'s CommandDispatcher's no-op command, which takes no argument and completes."""

TEST_ARGS = {"arg1": 1, "arg2": 1.5, "arg3": 1}
"""`TEST_COMMAND`'s arguments."""

SET_ID_FILTER = "events.SET_ID_FILTER"
"""The event manager's command that sets one event ID's filter."""

UNUSED_EVENT_ID = 2**32 - 1
"""An event ID no event of the deployment uses."""

GAIN = "mock.gain"
"""A channel of the mock whose value is an F32."""

EVENT_KINDS = [
    ("mock.Numbers", [7, -3], 1_500_007_000, "WARNING_LO", "a 7 b -3"),
    ("mock.Moded", ["fast", True], 2 * NS, "COMMAND", "mode fast ok True"),
    ("mock.Said", ["hello"], 0, "ACTIVITY_LO", "said hello"),
]
"""The mock's events: name, arguments, time tag in ns, severity and the text its format gives them."""


class Malformed(NamedTuple):
    """A packet that is not one whole event.

    Attributes:
        label: the row's name.
        bad: gives the packet's bytes from the packer.
        message: the refusal's message, as a pattern.
    """

    label: str
    bad: Callable[[TlmPacker], bytes]
    message: str


MALFORMED = [
    Malformed(
        "unknown_id",
        lambda packer: packer.event_packet("mock.Numbers", NS, [7, -3], event_id=0x1003),
        r"downlinked packet 1 is not a decodable event: ",
    ),
    Malformed(
        "shorter_than_an_id",
        lambda packer: packer.event_packet("mock.Numbers", NS, [7, -3])[:4],
        r"downlinked packet 1 is not one whole event: 0 decoded, 0 of 2 bytes",
    ),
    Malformed(
        "one_trailing_byte",
        lambda packer: packer.event_packet("mock.Numbers", NS, [7, -3]) + b"\0",
        r"downlinked packet 1 is not one whole event: 1 decoded, 23 of 24 bytes",
    ),
]
"""Each way a packet is not one whole event."""


OUT_OF_STEP = {
    "absent-command": lambda command, unknown: command.update(opcode=unknown),
    "one-argument-short": lambda command, unknown: command["formalParams"].pop(),
}
"""Each edit of `TEST_COMMAND`'s entry in the dictionary: given it and an opcode no instance has, makes it
differ from the deployment's definition. A station on the edited dictionary codes a command the deployment
does not take."""


class Response(NamedTuple):
    """A command F´ gives a response to, and the response.

    Attributes:
        label: the row's name.
        command: the command sent.
        args: its arguments.
        response: the `Fw.CmdResponse` constant name F´ gives it.
        edit: the `OUT_OF_STEP` edit of the dictionary the station sends it by, or `None` for the deployment's.
    """

    label: str
    command: str
    args: Mapping[str, Any]
    response: str
    edit: Callable[[dict[str, Any], int], object] | None


RESPONSES = [
    Response("completes", NO_OP, {}, "OK", None),
    Response("handler-refuses", SET_ID_FILTER, {"ID": 0, "idFilterEnabled": "DISABLED"}, "EXECUTION_ERROR", None),
    Response("not-defined", TEST_COMMAND, TEST_ARGS, "INVALID_OPCODE", OUT_OF_STEP["absent-command"]),
    Response("arguments-unfit", TEST_COMMAND, TEST_ARGS, "FORMAT_ERROR", OUT_OF_STEP["one-argument-short"]),
]
"""Each way a command ends that F´ gives a response to."""


class End(NamedTuple):
    """An event the dispatcher raises, queued on the pins' downlink.

    Attributes:
        name: `<instance>.<event>`.
        command: the command whose opcode the event reports, or `None` for an event that reports none.
        extra: the event's arguments after the opcode, an enum by constant name.
    """

    name: str
    command: str | None
    extra: tuple[str | int, ...] = ()


class Answer(NamedTuple):
    """Commands sent and the dispatcher's events queued, and the answers the station holds.

    Attributes:
        label: the row's name.
        sent: each command sent, its arguments and its context, in order.
        events: the events queued on the downlink, oldest first.
        answers: the station's `responses()`.
    """

    label: str
    sent: tuple[tuple[str, Mapping[str, Any], int], ...]
    events: tuple[End, ...]
    answers: list[tuple[int, str, None]]


DISPATCHED = "cmdDisp.OpCodeDispatched"
"""The dispatcher's event, with the opcode and the port, that F´ raises before each command's end."""

PORT = 0
"""The dispatcher's port a command is dispatched to."""

COMPLETED = "cmdDisp.OpCodeCompleted"
"""The dispatcher's event for a command that completed."""

INVALID = "cmdDisp.InvalidCommand"
"""The dispatcher's event for a command whose opcode it does not know."""

ERROR = "cmdDisp.OpCodeError"
"""The dispatcher's event for a command whose handler refused it."""

ANSWERS = [
    Answer(
        "oldest-first",
        ((NO_OP, {}, 1), (TEST_COMMAND, TEST_ARGS, 2), (NO_OP, {}, 3)),
        (
            End(DISPATCHED, NO_OP, (PORT,)),
            End(COMPLETED, NO_OP),
            End(DISPATCHED, TEST_COMMAND, (PORT,)),
            End(COMPLETED, TEST_COMMAND),
            End(DISPATCHED, NO_OP, (PORT,)),
            End(COMPLETED, NO_OP),
        ),
        [(1, "OK", None), (2, "OK", None), (3, "OK", None)],
    ),
    Answer(
        "error-named",
        ((NO_OP, {}, 1),),
        (End(DISPATCHED, NO_OP, (PORT,)), End(ERROR, NO_OP, ("EXECUTION_ERROR",))),
        [(1, "EXECUTION_ERROR", None)],
    ),
    Answer("invalid-opcode", ((NO_OP, {}, 1),), (End(INVALID, NO_OP),), [(1, "INVALID_OPCODE", None)]),
    Answer(
        "another-sender",
        ((NO_OP, {}, 1),),
        (End(INVALID, "cmdDisp.CMD_NO_OP_STRING"), End(COMPLETED, NO_OP)),
        [(1, "OK", None)],
    ),
    Answer(
        "non-opcode-event",
        ((NO_OP, {}, 1),),
        (End("cmdDisp.MalformedCommand", None, ("SIZE_MISMATCH",)), End(ERROR, NO_OP, ("EXECUTION_ERROR",))),
        [(1, "EXECUTION_ERROR", None)],
    ),
    Answer("not-yet", ((NO_OP, {}, 1),), (), []),
]
"""Each way the dispatcher's events answer, or do not answer, the commands sent."""


def _unknown_opcode(configuration: str) -> int:
    """An opcode no instance of the configuration's deployment has.

    Args:
        configuration: the configuration.

    Returns:
        One past the largest opcode.
    """
    document = json.loads(dictionary_path(configuration).read_text())
    return max(c["opcode"] for c in document["commands"]) + 1


class TestStationCodec:
    """The station on the mock's dictionary, and the packets it packs and reads."""

    @pytest.fixture(autouse=True)
    def _station(self, mock_dictionary: Dictionary) -> None:
        """Holds the mock's dictionary, the pins of no deployment, a station on them, and a packer on the dictionary.

        Args:
            mock_dictionary: the mock's dictionary.
        """
        self.dictionary = mock_dictionary
        self.pins: Any = ModuleType("no_deployment")
        self.station = FprimeStation(self.pins, mock_dictionary)
        self.packer = TlmPacker(mock_dictionary)

    def test_a_command_packet_is_f_prime_s(self) -> None:
        """Descriptor, opcode, then big-endian arguments; an F32 is truncated and a bool is 0xFF."""
        packet = self.station.encode_command("mock.setMock", self.dictionary.arguments("mock.setMock", ARGS))

        assert packet[:6] == struct.pack(">HI", 0, 0x1000), "the descriptor and opcode lead"
        assert packet[6:10] == struct.pack(">f", 0.1), "an F32 is four bytes"
        assert packet[10] == 0xFF, "a true bool is 0xFF"
        assert packet[11:15] == struct.pack(">i", 1), "an enum is its number"
        assert packet[15:39] == struct.pack(">3d", 1.0, 2.0, 3.0), "an array is its elements"
        assert packet[39:111] == struct.pack(">9d", *range(9)), "a matrix is its elements row by row"
        assert packet[111:] == bytes([7]), "a U8 is one byte, last"

    @pytest.mark.parametrize(
        ("name", "args", "error", "match"),
        [
            ("mock.setMock", {k: v for k, v in ARGS.items() if k != "mode"}, KeyError, "'mode'"),
        ],
        ids=["missing-argument"],
    )
    def test_a_command_the_station_cannot_encode_is_refused_naming_what(
        self, name: str, args: dict, error: type[BaseException], match: str
    ) -> None:
        """A missing argument raises naming it.

        Args:
            name: the command encoded.
            args: its arguments.
            error: what encoding raises.
            match: what the error names.
        """
        with pytest.raises(error, match=match):
            self.station.encode_command(name, args)

    def test_telemetry_packets_become_each_channel_s_tags_and_values_in_one_batch(self) -> None:
        """Arrays come back (N, *shape), an enum as its name, an F32 as F32 holds it.

        The channels' sizes differ, so each entry's length is the channel's, and a channel's entries
        in two packets come back in the order downlinked.
        """
        first = self.packer.packet(
            [
                (GAIN, 10_500_000_000, 0.1),
                ("mock.offset", 10_500_000_000, [1, 2, 3]),
                ("mock.mode", 10_500_001_000, 1),
            ],
        )
        second = self.packer.packet(
            [("mock.offset", 11 * NS, [4, 5, 6]), ("mock.mounting", 11 * NS, np.arange(9.0).reshape(3, 3))],
        )

        decoded = self.station.decode([self.packer.downlink([first, second])])

        assert set(decoded) == {GAIN, "mock.offset", "mock.mode", "mock.mounting"}, "every channel written is decoded"
        assert decoded["mock.offset"].times.tolist() == [10_500_000_000, 11 * NS], "a channel's tags follow its packets"
        np.testing.assert_array_equal(
            decoded["mock.offset"].values, [[1, 2, 3], [4, 5, 6]], err_msg="an array channel is (N, *shape)"
        )
        assert decoded["mock.mode"].times.tolist() == [10_500_001_000], "a microsecond is kept"
        assert decoded["mock.mode"].values.tolist() == ["fast"], "an enum comes back as its name"
        assert decoded[GAIN].values.tolist() == [float(np.float32(0.1))], "an F32 comes back as F32 holds it"
        np.testing.assert_array_equal(
            decoded["mock.mounting"].values, [np.arange(9.0).reshape(3, 3)], err_msg="a matrix keeps its shape"
        )

    def test_a_string_channel_comes_back_as_its_text(self) -> None:
        """A string is its text, the empty one included, and the entry after it is read where it ends."""
        first = self.packer.packet([("mock.note", NS, "v4.4.2"), (GAIN, NS, 0.5)])
        second = self.packer.packet([("mock.note", 2 * NS, ""), (GAIN, 2 * NS, 0.25)])

        decoded = self.station.decode([self.packer.downlink([first, second])])

        assert decoded["mock.note"].times.tolist() == [NS, 2 * NS], "each text keeps its time tag"
        assert decoded["mock.note"].values.tolist() == ["v4.4.2", ""], "a text, and the empty one, come back as written"
        assert decoded[GAIN].values.tolist() == [0.5, 0.25], "the entry after a string is read where the string ends"

    @pytest.mark.parametrize("several", [False, True], ids=["no-frame", "several-frames"])
    def test_a_drain_comes_back_as_the_packets_its_frames_carry(self, several: bool) -> None:
        """The pins' framed bytes come back deframed, as the packets and their sizes.

        Args:
            several: whether the drain holds several frames, or none.
        """
        packets = (
            [
                self.packer.packet([(GAIN, NS, 0.5)]),
                self.packer.packet([("mock.offset", 2 * NS, [1, 2, 3]), (GAIN, 2 * NS, 0.25)]),
            ]
            if several
            else []
        )
        self.pins.telemetry = lambda: self.packer.frames(packets)

        assert self.station.telemetry() == self.packer.downlink(packets), "the drain is the frames' packets, as sized"

    def _drain_of_two_frames(self, damaged: Callable[[bytes], bytes]) -> int:
        """Pins a drain of two one-packet frames, damaged, and gives the last frame's size.

        Args:
            damaged: gives the drain's bytes as the station is to read them, from the whole drain.

        Returns:
            The last frame's size in bytes.
        """
        packets = [self.packer.packet([(GAIN, NS, 0.5)]), self.packer.packet([(GAIN, 2 * NS, 0.25)])]
        frames = self.packer.frames(packets)
        self.pins.telemetry = lambda: damaged(frames)
        return len(self.packer.frames(packets[-1:]))

    def test_a_drain_cut_inside_its_last_frame_is_refused_keeping_the_cut_bytes(self) -> None:
        """A drain whose last frame is cut raises, naming the frame's remaining bytes left over and none discarded."""
        last = self._drain_of_two_frames(lambda frames: frames[:-5])

        with pytest.raises(
            ValueError, match=rf"the drain does not deframe whole: {last - 5} bytes left over, 0 discarded"
        ):
            self.station.telemetry()

    def test_a_drain_whose_last_frame_fails_its_crc_is_refused_discarding_it(self) -> None:
        """A drain whose last frame has a corrupted CRC byte raises, naming bytes discarded."""
        self._drain_of_two_frames(lambda frames: frames[:-3] + bytes([frames[-3] ^ 0xFF]) + frames[-2:])

        with pytest.raises(
            ValueError, match=r"the drain does not deframe whole: \d+ bytes left over, [1-9]\d* discarded"
        ):
            self.station.telemetry()

    @pytest.mark.parametrize("descriptor", ["FW_PACKET_COMMAND", "FW_PACKET_FILE"])
    def test_a_downlinked_packet_that_is_neither_telemetry_nor_an_event_is_refused(self, descriptor: str) -> None:
        """A packet whose descriptor is neither `FW_PACKET_TELEM` nor `FW_PACKET_LOG` raises `ValueError` naming both.

        The packet is the second of two, so the message names index 1.

        Args:
            descriptor: the `ComCfg.Apid` constant the bad packet holds.
        """
        good = self.packer.packet([(GAIN, NS, 0.5)])
        bad = self.packer.packet([(GAIN, NS, 0.5)], descriptor)

        with pytest.raises(
            ValueError, match=rf"downlinked packet 1 is {descriptor}, not FW_PACKET_TELEM or FW_PACKET_LOG"
        ):
            self.station.decode([self.packer.downlink([good, bad])])

    def test_decode_skips_event_packets_and_decodes_the_telemetry_around_them(self) -> None:
        """An event packet between two telemetry packets changes neither telemetry value nor its tag."""
        before = self.packer.packet([(GAIN, NS, 0.5)])
        event = self.packer.packet([], "FW_PACKET_LOG")
        after = self.packer.packet([(GAIN, 2 * NS, 0.25)])

        decoded = self.station.decode([self.packer.downlink([before, event, after])])

        assert set(decoded) == {GAIN}, "only the telemetry channel is decoded"
        assert decoded[GAIN].times.tolist() == [NS, 2 * NS], "each value keeps its tag, none shifted by the event"
        assert decoded[GAIN].values.tolist() == [0.5, 0.25], "both values are decoded whole"

    def test_a_packet_whose_descriptor_is_no_apid_constant_is_refused_naming_its_number(self) -> None:
        """A descriptor that no `ComCfg.Apid` constant has raises `ValueError` naming the number."""
        constants = self.dictionary.type("ComCfg.Apid").constants
        assert constants is not None, "`ComCfg.Apid` is an enum"
        number = max(constants.values()) + 1
        good = self.packer.packet([(GAIN, NS, 0.5)])
        bad = self.packer.packet([(GAIN, NS, 0.5)], number)

        with pytest.raises(ValueError, match=rf"downlinked packet 1 is {number}, not FW_PACKET_TELEM"):
            self.station.decode([self.packer.downlink([good, bad])])

    def test_a_telemetry_packet_holding_no_entry_decodes_to_nothing_alone_and_among_good_packets(self) -> None:
        """A descriptor with no entry after it adds no value, and leaves the packets around it intact."""
        empty = self.packer.packet([])
        first = self.packer.packet([(GAIN, NS, 0.5)])
        last = self.packer.packet([(GAIN, 2 * NS, 0.25)])

        alone = self.station.decode([self.packer.downlink([empty])])
        among = self.station.decode([self.packer.downlink([first, empty, last])])

        assert alone == {}, "a packet of no entry decodes to no channel"
        assert list(among) == [GAIN], "the packets around it decode"
        assert among[GAIN].times.tolist() == [NS, 2 * NS], "both neighbours' tags are kept"
        assert among[GAIN].values.tolist() == [0.5, 0.25], "both neighbours' values are kept"

    @pytest.mark.parametrize("above", [True, False], ids=["above-every-id", "below-every-id"])
    def test_an_entry_of_a_channel_the_dictionary_lacks_is_refused_naming_its_id(self, above: bool) -> None:
        """A channel ID not in the dictionary raises `ValueError` rather than misreading later entries.

        The ID lies beyond the largest ID or short of the smallest, which the search for it finds by
        different routes.

        Args:
            above: whether the ID is above every ID the dictionary holds, or below.
        """
        ids = [*self.dictionary.channels_by_id, *(string.id for string in self.dictionary.strings.values())]
        assert min(ids) > 0, "an ID below the smallest exists only while the smallest is above 0"
        unknown_id = max(ids) + 1 if above else min(ids) - 1
        good = self.packer.packet([(GAIN, NS, 0.5)])
        unknown = self.packer.with_channel_id(good, unknown_id)

        with pytest.raises(
            ValueError, match=rf"downlinked packet 1 holds channel ID {unknown_id:#x}, not in the dictionary"
        ):
            self.station.decode([self.packer.downlink([good, unknown])])

    @pytest.mark.parametrize(
        "length",
        [
            lambda empty, one, two: empty - 1,
            lambda empty, one, two: empty + 1,
            lambda empty, one, two: two - 4,
            lambda empty, one, two: two - 1,
            lambda empty, one, two: one + 1,
        ],
        ids=[
            "inside-the-descriptor",
            "inside-the-first-channel-id",
            "second-entry-overruns-by-a-field",
            "second-entry-overruns-by-a-byte",
            "inside-the-second-channel-id",
        ],
    )
    def test_a_packet_cut_short_is_refused_naming_its_index(self, length: Callable[[int, int, int], int]) -> None:
        """A packet cut inside its descriptor, a channel ID, or an entry's value raises `ValueError`.

        The packet holds two entries and is the second of two, so the message names index 1.

        Args:
            length: the length to cut to, from the sizes of a packet of no entry, one and two.
        """
        entries = [(GAIN, NS, 0.5), (GAIN, NS, 0.25)]
        good = self.packer.packet(entries[:1])
        two = self.packer.packet(entries)
        sizes = (len(self.packer.packet([])), len(good), len(two))

        with pytest.raises(ValueError, match=r"downlinked packet 1 is cut short"):
            self.station.decode([self.packer.downlink([good, two[: length(*sizes)]])])

    @pytest.mark.parametrize(
        "text", ["", "ab"], ids=["inside-a-string-s-length-prefix", "a-string-s-text-overruns-by-a-byte"]
    )
    def test_a_string_entry_cut_short_is_refused_naming_its_index(self, text: str) -> None:
        """A packet cut inside a string's length prefix, or short of its text, raises `ValueError`.

        The cut is one byte short of an entry for `text`: of an empty one, the end of the length prefix;
        of a non-empty one, the end of the text. The packet is the second of two, so the message names index 1.

        Args:
            text: the string entry's text.
        """
        good = self.packer.packet([(GAIN, NS, 0.5)])
        noted = self.packer.packet([("mock.note", NS, text)])

        with pytest.raises(ValueError, match=r"downlinked packet 1 is cut short"):
            self.station.decode([self.packer.downlink([good, noted[:-1]])])

    @pytest.mark.parametrize(
        ("name", "args", "t_ns", "severity", "text"),
        EVENT_KINDS,
        ids=["numbers", "enum_and_bool", "string"],
    )
    def test_events_decodes_each_kind_of_argument_as_fprime_gds_does(
        self, name: str, args: list, t_ns: int, severity: str, text: str
    ) -> None:
        """An event comes back with its module-less name, its tag to the ns, its severity and its text.

        Args:
            name: the event, `<instance>.<event>`.
            args: its arguments.
            t_ns: its time tag in ns.
            severity: the severity's name.
            text: the text its format string gives its arguments.
        """
        packet = self.packer.event_packet(name, t_ns, args)

        found = self.station.events([self.packer.downlink([packet])])

        assert found == [EventRecord(t_ns, name, severity, text)], "the event is read whole"

    def test_events_come_in_downlink_order_across_drains_among_telemetry_packets(self) -> None:
        """Telemetry packets are skipped, events keep their order across drains, and equal tags merge none."""
        first = self.packer.event_packet("mock.Numbers", NS, [1, 2])
        telemetry = self.packer.packet([(GAIN, NS, 0.5)])
        second = self.packer.event_packet("mock.Said", 2 * NS, ["a"])
        third = self.packer.event_packet("mock.Said", 2 * NS, ["b"])

        found = self.station.events([self.packer.downlink([first, telemetry, second]), self.packer.downlink([third])])

        assert found == [
            EventRecord(NS, "mock.Numbers", "WARNING_LO", "a 1 b 2"),
            EventRecord(2 * NS, "mock.Said", "ACTIVITY_LO", "said a"),
            EventRecord(2 * NS, "mock.Said", "ACTIVITY_LO", "said b"),
        ], "every event is kept, in the order downlinked"

    def test_events_of_a_downlink_holding_none_is_empty(self) -> None:
        """A drain of telemetry only gives no event."""
        telemetry = self.packer.packet([(GAIN, NS, 0.5)])

        assert self.station.events([self.packer.downlink([telemetry])]) == [], "telemetry alone holds no event"

    @pytest.mark.parametrize(("bad", "match"), [pytest.param(row.bad, row.message, id=row.label) for row in MALFORMED])
    def test_a_packet_that_is_not_exactly_one_whole_event_is_refused_naming_it(
        self, bad: Callable[[TlmPacker], bytes], match: str
    ) -> None:
        """A packet that is not one whole event raises `ValueError` naming it, after a good packet.

        The packet is the second of two, so the message names index 1.

        Args:
            bad: gives the bad packet's bytes from the packer.
            match: the message.
        """
        good = self.packer.event_packet("mock.Numbers", NS, [7, -3])

        with pytest.raises(ValueError, match=match):
            self.station.events([self.packer.downlink([good, bad(self.packer)])])


def test_an_entry_of_an_uncoded_channel_is_refused_naming_it(dictionary: Dictionary) -> None:
    """A packet whose one entry holds the ID of an F´ subtopology's struct channel raises, naming the channel.

    Args:
        dictionary: the configuration's real dictionary, which holds the subtopologies' struct channels.
    """
    packer = TlmPacker(dictionary)
    coded = packer.packet([("cmdDisp.CommandsDispatched", NS, 1)])
    uncoded = packer.with_channel_id(coded, min(dictionary.uncoded))

    with pytest.raises(ValueError, match=r"version\.CustomVersion\d\d"):
        FprimeStation(cast("Pins", ModuleType("no_deployment")), dictionary).decode([packer.downlink([uncoded])])


class TestStationAnswers:
    """The station's answers to commands, from the dispatcher's events queued on mock pins."""

    @pytest.fixture(autouse=True)
    def _station(self, dictionary: Dictionary) -> None:
        """Holds the deployment's dictionary, mock pins that keep what is uplinked, a station on them and a packer.

        Args:
            dictionary: the deployment's dictionary.
        """
        self.dictionary = dictionary
        self.packer = TlmPacker(dictionary)
        self.pins: Any = ModuleType("no_deployment")
        self.uplinked: list[bytes] = []
        self.pins.uplink = self.uplinked.append
        self.station = FprimeStation(self.pins, dictionary)

    @pytest.mark.parametrize("row", ANSWERS, ids=[row.label for row in ANSWERS])
    def test_the_station_answers_each_command_from_the_dispatcher_s_end_events(self, row: Answer) -> None:
        """Each end event answers the oldest command of its opcode, and an event that ends none answers none.

        Args:
            row: the commands sent, the events queued, and the answers the station holds.
        """
        packets = [
            self.packer.event_packet(
                end.name,
                NS,
                [*([self.dictionary.command(end.command).opcode] if end.command else []), *end.extra],
            )
            for end in row.events
        ]
        downlink = [self.packer.frames(packets)]
        self.pins.telemetry = lambda: downlink.pop() if downlink else b""
        for command, args, context in row.sent:
            self.station.uplink(command, args, context)

        assert self.station.responses() == row.answers, "each command is answered by its own opcode's end event"


class TestStationOnADeployment:
    """The station commanding a deployment through F´'s uplink, and the responses it holds by the end of a frame."""

    @pytest.fixture(autouse=True)
    def _wired(self, wired_copy: WiredCopy, tmp_path: Path) -> None:
        """Holds the wired copy, its station and step, and a directory for a dictionary edited.

        Args:
            wired_copy: the test's booted copy wired to the bus, with its station.
            tmp_path: the test's directory.
        """
        self.copy = wired_copy
        self.station = wired_copy.station
        self.step = wired_copy.step
        self.tmp_path = tmp_path

    def out_of_step(self, edit: Callable[[dict[str, Any], int], object]) -> FprimeStation:
        """A station on the same copy whose dictionary differs from the deployment's by one edit.

        Args:
            edit: an `OUT_OF_STEP` edit of `TEST_COMMAND`'s entry.

        Returns:
            The station.
        """
        document = json.loads(self.station.dictionary.path.read_text())
        command = next(c for c in document["commands"] if unqualified(c["name"]) == TEST_COMMAND)
        edit(command, _unknown_opcode(self.copy.configuration))
        path = self.tmp_path / "edited.json"
        path.write_text(json.dumps(document))
        return FprimeStation(self.copy.fsw, Dictionary(path))

    def test_commands_in_successive_frames_arrive_as_sent_and_are_answered_by_the_end_of_their_frame(self) -> None:
        """Three frames from the first after boot, each with its own command, are each answered in their frame."""
        answers, texts = [], []
        for frame, t_ns in enumerate([FIRST, 2 * NS, 3 * NS], start=1):
            self.station.uplink(TEST_COMMAND, {"arg1": frame, "arg2": 1.5, "arg3": frame}, frame)
            self.step(t_ns)
            answers.append(self.station.responses())
            texts += [event.text for event in self.copy.events() if event.name == "cmdDisp.TestCmd1Args"]

        assert answers == [[(frame, "OK", None)] for frame in (1, 2, 3)], "each frame answers its own command"
        assert texts == [f"TEST_CMD_1 args: I32: {k}, F32: 1.500000, U8: {k}" for k in (1, 2, 3)], (
            "each arrived as sent"
        )

    @pytest.mark.parametrize("row", RESPONSES, ids=[row.label for row in RESPONSES])
    def test_each_response_f_prime_gives_is_held_by_the_end_of_its_frame(self, row: Response) -> None:
        """A command sent before a step is answered after it, with the response F´ gave it.

        Args:
            row: the command, the response F´ gives it, and the edit of the dictionary it is sent by.
        """
        station = self.station if row.edit is None else self.out_of_step(row.edit)
        station.uplink(row.command, row.args, 7)

        self.step(FIRST)

        assert station.responses() == [(7, row.response, None)], "the response comes with the frame that ran it"

    def test_a_packet_f_prime_cannot_decode_is_answered_by_its_event_and_the_stations_command_keeps_its_answer(
        self,
    ) -> None:
        """A command packet cut inside its opcode comes down as `MalformedCommand`, beside the station's own answer."""
        packer = TlmPacker(self.station.dictionary)
        cut = self.station.encode_command(NO_OP, {})[:-1]
        self.copy.fsw.uplink(packer.frames([cut]))
        self.station.uplink(NO_OP, {}, 1)

        self.step(FIRST)

        assert self.station.responses() == [(1, "OK", None)], "the station's own command is answered"
        assert "cmdDisp.MalformedCommand" in [event.name for event in self.copy.events()], "F´ reports the packet"

    def test_the_only_command_of_the_busiest_frame_is_answered_by_its_end(self) -> None:
        """`DUMP_FILTER_STATE` after one ID filter downlinks its 7 events and is answered `OK` in its frame."""
        self.step(FIRST)
        self.copy.events()
        self.station.uplink(SET_ID_FILTER, {"ID": UNUSED_EVENT_ID, "idFilterEnabled": "ENABLED"}, 1)
        self.step(2 * NS)
        assert self.station.responses() == [(1, "OK", None)], "the filter is set"
        self.copy.events()
        self.station.uplink("events.DUMP_FILTER_STATE", {}, 2)

        self.step(3 * NS)

        names = [event.name for event in self.copy.events()]
        assert names.count("events.SEVERITY_FILTER_STATE") == 6, "the frame downlinks each severity's state"
        assert names.count("events.ID_FILTER_ENABLED") == 1, "the frame downlinks the one filter set"
        assert self.station.responses() == [(2, "OK", None)], "the command is answered by the end of its frame"

    def test_several_commands_in_one_frame_two_of_them_the_same_are_each_answered_by_its_end_in_order(self) -> None:
        """No-op, test command and no-op again are answered in order, each to its own context."""
        self.station.uplink(NO_OP, {}, 1)
        self.station.uplink(TEST_COMMAND, TEST_ARGS, 2)
        self.station.uplink(NO_OP, {}, 3)

        self.step(FIRST)

        assert self.station.responses() == [(1, "OK", None), (2, "OK", None), (3, "OK", None)], (
            "each command is answered in order, to its own context"
        )
