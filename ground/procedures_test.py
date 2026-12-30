"""The ground driven tick by tick against a stub edge: its waits, its commands and its record.

The stub edge holds a mock component's dictionary, generated from FPP alone, and answers and writes
what each test gives it; the tests that fly Leo500 host it, as a stub build, in `FswHost`.
"""

import json
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from wise_dynamics.basilisk import FswHost, ImuSpacecraft
from wise_dynamics.basilisk.scenarios.leo500 import Leo500

from fsw.codegen.dictionary import ChannelWrites, Dictionary, EventRecord
from ground.conftest import GroundRun, sends, sends_noting_time
from ground.procedures import CommandFailedError, Ground
from harness.runs import read_run

NS = 1_000_000_000
"""ns per s."""


class StubEdge:
    """A radio edge whose responses and writes a test queues, and which keeps what was uplinked.

    Attributes:
        period_s: s, the flight software's period.
        failure: never set; the stub's ticks do not fail.
    """

    period_s = 1.0
    failure = None

    def __init__(self, dictionary: Dictionary) -> None:
        """Holds the dictionary, with nothing queued.

        Args:
            dictionary: the mock's dictionary.
        """
        self.dictionary = dictionary
        self.uplinked: list[tuple[str, Mapping[str, Any], int]] = []
        self.answers: list[tuple[int, str, str | None]] = []
        self.writes: list[tuple[str, int, Any] | EventRecord] = []
        self.drains_decoded = 0

    def uplink(self, name: str, args: Mapping[str, Any], context: int) -> None:
        """Keeps the command, its arguments and its context.

        Args:
            name: `<instance>.<command>`.
            args: its arguments by parameter name.
            context: the ground's number for it.
        """
        self.uplinked.append((name, args, context))

    def responses(self) -> list[tuple[int, str, str | None]]:
        """Drains the queued responses.

        Returns:
            `(context, response, reason)` triples.
        """
        drained, self.answers = self.answers, []
        return drained

    def telemetry(self) -> list[tuple[str, int, Any] | EventRecord]:
        """Drains the queued downlink, which holds events among the writes, as the real drain holds event packets.

        Returns:
            `(channel name, time tag in ns, value)` triples and `EventRecord`s, in the order queued.
        """
        drained, self.writes = self.writes, []
        return drained

    def decode(
        self, downlinks: Sequence[list[tuple[str, int, Any] | EventRecord]], names: Collection[str] | None = None
    ) -> dict[str, ChannelWrites]:
        """Decodes downlinks as the Python build does, packing each channel's values in one batch.

        Args:
            downlinks: as `telemetry` gave them, oldest first.
            names: the channels to decode; every channel when `None`.

        Returns:
            For each channel downlinked, its `ChannelWrites`.
        """
        self.drains_decoded += len(downlinks)
        merged: dict[str, tuple[list[int], list[Any]]] = {}
        for downlink in downlinks:
            for write in downlink:
                if isinstance(write, EventRecord):
                    continue
                name, t_ns, value = write
                if names is None or name in names:
                    times, values = merged.setdefault(name, ([], []))
                    times.append(t_ns)
                    values.append(value)
        return {
            name: ChannelWrites(
                np.array(times, dtype=np.int64),
                self.dictionary.telemetry_channel(name).pack_many(values),
            )
            for name, (times, values) in merged.items()
        }

    def events(self, downlinks: Sequence[list[tuple[str, int, Any] | EventRecord]]) -> list[EventRecord]:
        """The events among downlinks.

        Args:
            downlinks: as `telemetry` gave them, oldest first.

        Returns:
            Every `EventRecord` they hold, oldest first.
        """
        return [write for downlink in downlinks for write in downlink if isinstance(write, EventRecord)]


@pytest.fixture
def edge(mock_dictionary: Dictionary) -> StubEdge:
    """A stub edge on the mock's dictionary, with nothing queued.

    Args:
        mock_dictionary: the mock's dictionary.

    Returns:
        The edge.
    """
    return StubEdge(mock_dictionary)


def test_sleep_wakes_at_the_first_tick_at_or_after_its_duration(edge: StubEdge) -> None:
    """From t = 0 at 1 s ticks, `sleep(2.5)` resumes at t = 3 s, not before.

    Args:
        edge: the stub edge.
    """
    seen = []

    async def procedure(ground: Ground) -> None:
        """Sleeps 2.5 s, then records the time.

        Args:
            ground: the ground running it.
        """
        await ground.sleep(2.5)
        seen.append(ground.now_s)

    run = GroundRun(edge, procedure)
    run.tick(1, 2)
    assert seen == []

    run.tick(3)

    assert seen == [3.0]


def test_until_checks_now_then_each_tick_and_times_out_at_its_deadline(edge: StubEdge) -> None:
    """A condition already true passes at once; one never true raises at the tick its time runs out.

    The timeout is kept whole in `failure` and raised from the tick.

    Args:
        edge: the stub edge.
    """
    seen = []

    async def procedure(ground: Ground) -> None:
        """Waits on a true condition, records the time, then waits on a false one.

        Args:
            ground: the ground running it.
        """
        await ground.until(lambda: True, timeout_s=0.0)
        seen.append(ground.now_s)
        await ground.until(lambda: False, timeout_s=2.0)

    run = GroundRun(edge, procedure)
    assert seen == [0.0]
    run.tick(1)

    with pytest.raises(
        TimeoutError,
        match=(
            r"at t = 2.0 s waiting until the condition at procedures_test.py:\d+ holds,"
            r" by t = 2.0 s"
        ),
    ) as raised:
        run.tick(2)

    assert run.ground.failure is raised.value


def test_send_uplinks_the_command_by_name_and_returns_on_its_ok(edge: StubEdge) -> None:
    """The command goes up by name under a fresh context, and its `OK` resumes the procedure.

    The command log holds the command, its arguments as JSON, and its response and time.

    Args:
        edge: the stub edge.
    """
    seen = []

    run = GroundRun(edge, sends_noting_time(seen, ("mock.setMode", {"mode": "fast"})))
    assert edge.uplinked == [("mock.setMode", {"mode": "fast"}, 1)]
    run.tick(1)
    assert seen == []

    edge.answers.append((1, "OK", None))
    run.tick(2)

    assert seen == [2.0]
    assert run.ground.command_log == [
        {
            "t_s": 0.0,
            "name": "mock.setMode",
            "args": {"mode": "fast"},
            "context": 1,
            "response": "OK",
            "response_t_s": 2.0,
            "reason": None,
        }
    ]


def test_send_types_the_arguments_into_the_command_s_fpp_types_and_logs_them_as_plain_json(
    edge: StubEdge,
) -> None:
    """The edge gets an F32 as F32 holds it and an array as an array; the log holds plain JSON.

    The log keeps an array as a list and a numpy scalar as a float, as JSON writes them.

    Args:
        edge: the stub edge.
    """
    offset, gain = np.array([1.0, 2.0, 3.0]), np.float32(0.1)
    run = GroundRun(edge, sends("mock.setOffset", offset=offset, gain=gain))

    [(name, args, context)] = edge.uplinked
    assert (name, sorted(args), context) == ("mock.setOffset", ["gain", "offset"], 1)
    assert args["gain"] == float(np.float32(0.1))
    assert isinstance(args["offset"], np.ndarray)
    np.testing.assert_array_equal(args["offset"], [1.0, 2.0, 3.0])
    logged = json.loads(json.dumps(run.ground.command_log))
    assert logged[0]["args"] == {"offset": [1.0, 2.0, 3.0], "gain": float(np.float32(0.1))}
    assert type(run.ground.command_log[0]["args"]["gain"]) is float


@pytest.mark.parametrize(
    ("name", "args", "error", "match"),
    [
        ("mock.setMod", {"mode": "fast"}, KeyError, "'mock.setMod'"),
        ("mock.setMode", {"mood": "fast"}, ValueError, r"mock\.setMode takes \[[^\]]*\].*\bmood\b"),
    ],
    ids=["unknown-command", "misnamed-argument"],
)
def test_send_refuses_a_command_the_dictionary_cannot_type_before_uplink(
    edge: StubEdge, name: str, args: dict, error: type[BaseException], match: str
) -> None:
    """An unknown command, or arguments that do not fit, raise at `send`, and nothing goes up.

    Args:
        edge: the stub edge.
        name: the command sent.
        args: its arguments.
        error: what `send` raises.
        match: what the error names.
    """
    with pytest.raises(error, match=match):
        GroundRun(edge, sends(name, **args))

    assert edge.uplinked == []


def test_consecutive_commands_take_fresh_contexts_and_each_resumes_on_its_own_answer(
    edge: StubEdge,
) -> None:
    """Two sends uplink under contexts 1 and 2; an answer under another context resumes neither.

    Args:
        edge: the stub edge.
    """
    seen = []

    run = GroundRun(
        edge, sends_noting_time(seen, ("mock.setMode", {"mode": "fast"}), ("mock.setMode", {"mode": "slow"}))
    )
    edge.answers.append((1, "OK", None))
    run.tick(1)
    edge.answers.append((7, "OK", None))
    run.tick(2)
    assert seen == [1.0]
    edge.answers.append((2, "OK", None))
    run.tick(3)

    assert seen == [1.0, 3.0]
    assert [context for *_, context in edge.uplinked] == [1, 2]
    assert [(e["context"], e["response"], e["response_t_s"]) for e in run.ground.command_log] == [
        (1, "OK", 1.0),
        (2, "OK", 3.0),
    ]


def test_a_command_answered_other_than_ok_fails_the_procedure_naming_it(edge: StubEdge) -> None:
    """A `VALIDATION_ERROR` raises `CommandFailedError` naming the command and the response.

    Args:
        edge: the stub edge.
    """
    run = GroundRun(edge, sends("mock.setMode", mode="slow"))
    edge.answers.append((1, "VALIDATION_ERROR", "not in this mode"))

    with pytest.raises(
        CommandFailedError, match="mock.setMode was answered VALIDATION_ERROR: not in this mode"
    ) as raised:
        run.tick(1)

    assert raised.value.reason == "not in this mode"
    assert run.ground.command_log[0]["response"] == "VALIDATION_ERROR"
    assert run.ground.command_log[0]["reason"] == "not in this mode"


@pytest.mark.parametrize(
    ("timeout_s", "quiet", "raised_at"),
    [(1.0, (), 1), (1.5, (1,), 2)],
    ids=["ends-on-a-tick", "ends-between-ticks"],
)
def test_a_command_never_answered_times_out_when_its_wait_ends_and_not_before(
    edge: StubEdge, timeout_s: float, quiet: tuple[int, ...], raised_at: int
) -> None:
    """With no response, `send` raises at the first tick at or after its timeout, and not at an earlier one.

    Args:
        edge: the stub edge.
        timeout_s: s, how long `send` waits.
        quiet: s, the ticks before the one that raises, which pass.
        raised_at: s, the tick that raises.
    """
    run = GroundRun(edge, sends("mock.setMode", timeout_s=timeout_s, mode="fast"))
    run.tick(*quiet)

    with pytest.raises(
        TimeoutError,
        match=rf"at t = {raised_at}\.0 s waiting until mock\.setMode is answered, by t = {timeout_s} s",
    ):
        run.tick(raised_at)


def test_a_response_arriving_in_the_tick_the_wait_ends_ends_the_command_in_that_response(edge: StubEdge) -> None:
    """An answer at the tick the least wait runs out resumes the procedure there, and no timeout is raised.

    Args:
        edge: the stub edge.
    """
    seen = []

    run = GroundRun(edge, sends_noting_time(seen, ("mock.setMode", {"timeout_s": 1.0, "mode": "fast"})))
    edge.answers.append((1, "OK", None))

    run.tick(1)

    assert seen == [1.0], "the procedure resumes at 1.0"
    assert [(entry["response"], entry["response_t_s"]) for entry in run.ground.command_log] == [("OK", 1.0)], (
        "OK is logged at 1.0"
    )


def test_every_downlinked_value_is_recorded_with_its_tag_in_order_and_tlm_reads_the_newest(edge: StubEdge) -> None:
    """Each channel's downlinked values land in `tlm/` and `tlm_t/` in order, the last tick's too.

    `tlm` reads nothing before the first value, then the channel's newest. A value downlinked
    after the ground's last tick is recorded as well. A channel never downlinked has no dataset.

    Args:
        edge: the stub edge.
    """
    seen = []

    async def procedure(ground: Ground) -> None:
        """Records `mock.offset` at every tick.

        Args:
            ground: the ground running it.
        """
        while True:
            seen.append(ground.tlm("mock.offset"))
            await ground.sleep(1.0)

    run = GroundRun(edge, procedure)
    edge.writes.append(("mock.offset", NS, np.array([1.0, 2.0, 3.0])))
    run.tick(1, 2)
    edge.writes.append(("mock.offset", 3 * NS, np.array([4.0, 5.0, 6.0])))
    run.tick(3)
    edge.writes.append(("mock.offset", 4 * NS, np.array([7.0, 8.0, 9.0])))

    datasets = run.ground.telemetry_datasets()

    assert [None if value is None else value.tolist() for value in seen] == [
        None,
        [1.0, 2.0, 3.0],
        [1.0, 2.0, 3.0],
        [4.0, 5.0, 6.0],
    ]
    assert sorted(datasets) == ["tlm/mock.offset", "tlm_t/mock.offset"]
    values, units = datasets["tlm/mock.offset"]
    np.testing.assert_array_equal(values, np.arange(1.0, 10.0).reshape(3, 3))
    assert units == "m"
    times, units = datasets["tlm_t/mock.offset"]
    np.testing.assert_array_equal(times, [1.0, 3.0, 4.0])
    assert units == "s"


def test_tlm_reads_a_channel_from_the_newest_downlink_holding_it(edge: StubEdge) -> None:
    """A channel absent from the ticks since its value keeps that value; another channel is its own.

    Args:
        edge: the stub edge.
    """
    seen = []

    async def procedure(ground: Ground) -> None:
        """Records both channels at every tick.

        Args:
            ground: the ground running it.
        """
        while True:
            seen.append((ground.tlm("mock.gain"), ground.tlm("mock.mode")))
            await ground.sleep(1.0)

    run = GroundRun(edge, procedure)
    edge.writes.append(("mock.gain", NS, 0.5))
    edge.writes.append(("mock.mode", NS, "fast"))
    run.tick(1)
    edge.writes.append(("mock.gain", 2 * NS, 0.25))
    run.tick(2)
    run.tick(3)

    assert seen == [(None, None), (0.5, "fast"), (0.25, "fast"), (0.25, "fast")]


def test_tlm_reads_the_last_value_written_of_a_channel_written_twice_in_one_downlink(edge: StubEdge) -> None:
    """A channel written in two frames of one downlink reads as the later, and both are recorded.

    Args:
        edge: the stub edge.
    """
    seen = []

    async def procedure(ground: Ground) -> None:
        """Records the channel at every tick.

        Args:
            ground: the ground running it.
        """
        while True:
            seen.append(ground.tlm("mock.gain"))
            await ground.sleep(1.0)

    run = GroundRun(edge, procedure)
    edge.writes.append(("mock.gain", NS, 0.5))
    edge.writes.append(("mock.gain", 2 * NS, 0.25))
    run.tick(1)

    datasets = run.ground.telemetry_datasets()

    assert seen == [None, 0.25], "tlm reads the later of the two writes"
    np.testing.assert_array_equal(
        datasets["tlm/mock.gain"][0], np.array([0.5, 0.25], np.float32), err_msg="both writes are recorded"
    )
    np.testing.assert_array_equal(datasets["tlm_t/mock.gain"][0], [1.0, 2.0])


def test_a_string_channel_is_recorded_with_its_units(edge: StubEdge) -> None:
    """A string written reaches `tlm/` as its text, with the units its format gives.

    Args:
        edge: the stub edge.
    """

    async def procedure(ground: Ground) -> None:
        """Waits.

        Args:
            ground: the ground running it.
        """
        while True:
            await ground.sleep(1.0)

    run = GroundRun(edge, procedure)
    edge.writes.append(("mock.note", NS, "v4.4.2"))
    run.tick(1)

    values, units = run.ground.telemetry_datasets()["tlm/mock.note"]

    assert values.tolist() == ["v4.4.2"], "the string is recorded as its text"
    assert units == "tag", "the recording carries the string channel's units"


def test_polling_tlm_decodes_each_downlink_at_most_once_per_channel(edge: StubEdge) -> None:
    """A channel written once and polled every tick has each drain decoded once, not once per poll.

    The poll after the write reads the value, and every later poll reads it again without decoding
    the drains it has already searched.

    Args:
        edge: the stub edge.
    """
    ticks = 20
    seen = []

    async def procedure(ground: Ground) -> None:
        """Polls `mock.gain` at every tick.

        Args:
            ground: the ground running it.
        """
        while True:
            seen.append(ground.tlm("mock.gain"))
            await ground.sleep(1.0)

    run = GroundRun(edge, procedure)
    edge.writes.append(("mock.gain", NS, 0.5))
    run.tick(*range(1, ticks + 1))

    assert seen == [None] + [0.5] * ticks
    drains = ticks + 1
    assert edge.drains_decoded <= drains, f"{edge.drains_decoded} drains decoded over {drains} drains polled"


def test_a_period_that_is_not_a_whole_multiple_of_the_flight_software_s_is_refused(edge: StubEdge) -> None:
    """A ground period that would tick between flight software ticks is refused, naming both.

    Args:
        edge: the stub edge.
    """
    with pytest.raises(ValueError, match=r"1.5 s is not a whole multiple .* 1.0 s"):
        Ground(_returns, edge, dict, lambda: None, period_s=1.5)

    assert Ground(_returns, edge, dict, lambda: None, period_s=10.0).period_s == 10.0


async def _returns(ground: Ground) -> None:
    """A procedure that returns at once.

    Args:
        ground: the ground running it.
    """


class StubBuild(StubEdge):
    """The stub edge as a build `FswHost` hosts, for the flights: it plays the mock component.

    Each tick answers every command uplinked since the last tick `OK`, writes `setMode`'s mode,
    and writes the tick's time as `offset`.
    """

    def __init__(self, dictionary: Dictionary) -> None:
        """Holds the dictionary, with nothing uplinked.

        Args:
            dictionary: the mock's dictionary.
        """
        super().__init__(dictionary)
        self._run = 0

    def boot(self) -> None:
        """Boots with nothing to do."""

    def tick(self, t_ns: int, messages_by_role: Mapping[str, Any]) -> dict[str, Any]:
        """Runs the commands uplinked since the last tick, then writes the time.

        Args:
            t_ns: ns, the tick's time.
            messages_by_role: the vehicle's messages, unread.

        Returns:
            No actuator command.
        """
        for name, args, context in self.uplinked[self._run :]:
            self.answers.append((context, "OK", None))
            if name == "mock.setMode":
                self.writes.append(("mock.mode", t_ns, args["mode"]))
        self._run = len(self.uplinked)
        self.writes.append(("mock.offset", t_ns, np.array([t_ns / NS, 0.0, 0.0])))
        return {}


async def _commands_the_mock(ground: Ground) -> None:
    """Waits 60 s, sets the mock's mode and waits for the mock to report it.

    Args:
        ground: the ground running it.
    """
    await ground.sleep(60.0)
    await ground.send("mock.setMode", mode="fast")
    await ground.until(lambda: ground.tlm("mock.mode") == "fast", timeout_s=5.0)


def test_the_record_is_the_same_whatever_the_ground_s_period_and_whether_it_stops(
    mock_dictionary: Dictionary,
) -> None:
    """A ground ticking every second without stopping, every second, or every 10 s, records alike.

    Every dataset of the run file, truth and telemetry, is equal row for row. The ground that does
    not stop last ticks at the run's end; one that stops last ticks where its procedure returned,
    at 61 s on a 1 s ground and at 70 s on a 10 s one, which sees the command's answer then.

    Args:
        mock_dictionary: the mock's dictionary.
    """
    flights = {}
    for period_s, stops in ((1.0, False), (1.0, True), (10.0, True)):
        vehicle = ImuSpacecraft()
        scenario = Leo500(vehicle)
        fsw = StubBuild(mock_dictionary)
        stop = scenario.stop_ground if stops else lambda: None
        tracking = vehicle.tracking()
        ground = Ground(_commands_the_mock, fsw, tracking, stop, period_s=period_s)
        host = FswHost(fsw, vehicle)
        datasets = scenario.run(host, {}, duration_s=120.0, ground=ground)
        flights[period_s, stops] = (datasets | ground.telemetry_datasets(), ground.now_s)

    ticking, last_tick_s = flights.pop((1.0, False))
    assert ticking["tlm_t/mock.offset"][0][[0, -1]].tolist() == [1.0, 120.0]
    assert ticking["tlm_t/mock.mode"][0].tolist() == [61.0]
    assert last_tick_s == 120.0
    assert {key: last for key, (_, last) in flights.items()} == {
        (1.0, True): 61.0,
        (10.0, True): 70.0,
    }
    for flown, _ in flights.values():
        assert sorted(flown) == sorted(ticking)
        for name, (values, units) in ticking.items():
            np.testing.assert_array_equal(flown[name][0], values, err_msg=name)
            assert flown[name][1] == units


def test_tlm_refuses_a_channel_the_dictionary_lacks(edge: StubEdge) -> None:
    """A mistyped channel raises `KeyError` naming it, rather than reading `None` forever.

    Args:
        edge: the stub edge.
    """

    async def procedure(ground: Ground) -> None:
        """Reads a misspelled channel.

        Args:
            ground: the ground running it.
        """
        ground.tlm("mock.ofset")

    with pytest.raises(KeyError, match="'mock.ofset'"):
        GroundRun(edge, procedure)


def test_a_procedure_that_cannot_start_is_kept_whole(edge: StubEdge) -> None:
    """A procedure that does not take the ground fails at `Reset`, kept whole in `failure`.

    Args:
        edge: the stub edge.
    """

    async def procedure() -> None:
        """Takes no ground, so it cannot be started with one."""
        return None

    ground = Ground(cast(Any, procedure), edge, dict, lambda: None)

    with pytest.raises(TypeError) as raised:
        ground.Reset(0)

    assert ground.failure is raised.value


def test_reading_a_channel_again_within_one_tick_gives_its_value_without_decoding_again(edge: StubEdge) -> None:
    """A second `tlm` of a channel in the tick that read it returns the same value and decodes no drain.

    Args:
        edge: the stub edge.
    """
    seen = []
    decoded = []

    async def procedure(ground: Ground) -> None:
        """Reads `mock.gain` twice at every tick, noting the drains decoded between the reads.

        Args:
            ground: the ground running it.
        """
        while True:
            first = ground.tlm("mock.gain")
            before = edge.drains_decoded
            seen.append((first, ground.tlm("mock.gain")))
            decoded.append(edge.drains_decoded - before)
            await ground.sleep(1.0)

    run = GroundRun(edge, procedure)
    edge.writes.append(("mock.gain", NS, 0.5))
    run.tick(1)

    assert seen == [(None, None), (0.5, 0.5)], f"the two reads at each tick gave {seen}, not the same value twice"
    assert decoded == [0, 0], f"the second read decoded {decoded} drains at each tick, not none"


def test_the_ground_s_truth_is_what_its_tracking_gives_at_the_time_it_is_asked(edge: StubEdge) -> None:
    """`truth` returns the state the ground was built to read, read at each call.

    Args:
        edge: the stub edge.
    """
    state = {"r": np.zeros(3)}
    seen = []

    async def procedure(ground: Ground) -> None:
        """Reads the truth at two ticks.

        Args:
            ground: the ground running it.
        """
        seen.append(ground.truth())
        await ground.sleep(1.0)
        seen.append(ground.truth())

    ground = Ground(procedure, edge, lambda: dict(state), lambda: None)
    ground.Reset(0)
    ground.UpdateState(0)
    state["r"] = np.ones(3)
    ground.UpdateState(NS)

    read = [{name: value.tolist() for name, value in truth.items()} for truth in seen]
    assert read == [{"r": [0.0, 0.0, 0.0]}, {"r": [1.0, 1.0, 1.0]}], f"truth read {read}, not the state at each call"


def test_a_tick_after_the_procedure_returned_still_takes_the_downlink(edge: StubEdge) -> None:
    """Once the procedure has returned, later ticks fail nothing and the run file keeps what they downlink.

    Args:
        edge: the stub edge.
    """

    async def procedure(ground: Ground) -> None:
        """Waits one tick and returns.

        Args:
            ground: the ground running it.
        """
        await ground.sleep(1.0)

    run = GroundRun(edge, procedure)
    run.tick(1)
    edge.writes.append(("mock.gain", 2 * NS, 0.5))
    run.tick(2)

    assert edge.writes == [], "the tick took the downlink"
    values, _ = run.ground.telemetry_datasets()["tlm/mock.gain"]
    assert run.ground.failure is None, f"a tick after the return failed the run: {run.ground.failure!r}"
    assert values.tolist() == [0.5], f"the run file holds {values.tolist()}, not the later tick's 0.5"


class TestEventRecording:
    """The events the edge reports, as the run file's `events/` group."""

    @pytest.fixture(autouse=True)
    def _recording(self, edge: StubEdge) -> None:
        """Holds the mock edge and a ground running a procedure that only waits, reset at t = 0.

        Args:
            edge: the mock edge.
        """

        async def procedure(ground: Ground) -> None:
            """Waits tick after tick.

            Args:
                ground: the ground running it.
            """
            while True:
                await ground.sleep(1.0)

        self.edge = edge
        self.run = GroundRun(edge, procedure)

    def record(self, *ticks: int) -> dict[str, tuple[np.ndarray, str]]:
        """Runs the ground at each whole second given and gives its datasets.

        Args:
            *ticks: s, the ticks' times.

        Returns:
            What `telemetry_datasets` gives.
        """
        self.run.tick(*ticks)
        return self.run.ground.telemetry_datasets()

    def test_every_event_is_recorded_in_downlink_order_with_its_tag_in_seconds(self) -> None:
        """Each event is one row of the four `events/` datasets, in order, the last drain's included."""
        events = [
            EventRecord(NS, "mock.Numbers", "WARNING_LO", "a 1 b 2"),
            EventRecord(1_500_000_000, "mock.Moded", "COMMAND", "mode fast ok True"),
            EventRecord(2_250_000_000, "mock.Said", "ACTIVITY_LO", "said a"),
            EventRecord(3 * NS, "mock.Said", "ACTIVITY_LO", "said b"),
            EventRecord(3 * NS, "mock.Numbers", "WARNING_LO", "a 3 b 4"),
            EventRecord(4 * NS, "mock.Said", "ACTIVITY_LO", "said last"),
        ]
        self.edge.writes += events[:2]
        self.run.tick(1)
        self.edge.writes += events[2:3]
        self.run.tick(2)
        self.edge.writes += events[3:5]
        self.run.tick(3)
        self.edge.writes += events[5:]

        datasets = self.run.ground.telemetry_datasets()

        assert sorted(datasets) == [
            "events/name",
            "events/severity",
            "events/t_s",
            "events/text",
        ], "the four event datasets, no telemetry"
        times, units = datasets["events/t_s"]
        assert times.dtype == np.float64, "the tag is float64"
        assert times.tolist() == [1.0, 1.5, 2.25, 3.0, 3.0, 4.0], "one tag in s per event, in downlink order"
        assert units == "s", "the tag is in seconds"
        for key in ("name", "severity", "text"):
            values, units = datasets[f"events/{key}"]
            assert values.dtype.kind == "U", f"events/{key} holds strings"
            assert values.tolist() == [getattr(event, key) for event in events], f"events/{key} is one row per event"
            assert units == "", f"events/{key} has no units"

    def test_a_run_with_no_event_has_no_events_group(self) -> None:
        """Telemetry alone gives its datasets and none under `events/`."""
        self.edge.writes.append(("mock.gain", NS, 0.5))

        datasets = self.record(1)

        assert sorted(datasets) == ["tlm/mock.gain", "tlm_t/mock.gain"], (
            "a run without events has the telemetry datasets only"
        )

    def test_the_event_datasets_reach_the_run_file(self, tmp_path: Path) -> None:
        """Two events written through the run-file writer read back one row each, first and last intact.

        Args:
            tmp_path: where the run file is written.
        """
        self.edge.writes += [
            EventRecord(NS, "mock.Numbers", "WARNING_LO", "a 1 b 2"),
            EventRecord(2 * NS, "mock.Said", "ACTIVITY_LO", "said a"),
        ]
        datasets = self.record(1, 2)
        path = tmp_path / "run.h5"
        ImuSpacecraft().write_run_file(path, {"t_s": (np.array([0.0]), "s"), **datasets})

        run = read_run(path)

        for key in ("t_s", "name", "severity", "text"):
            assert len(run[f"events/{key}"]) == 2, f"events/{key} has one row per event"
        assert run["events/t_s"].tolist() == [1.0, 2.0], "the tags read back"
        assert [name.decode() for name in run["events/name"]] == ["mock.Numbers", "mock.Said"], "the names read back"
