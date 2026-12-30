"""What every radio edge decodes alike: the Python build's and the F´ build's.

The decode contract holds both to one dictionary from FPP alone, the `MockFrame` sub-topology's,
feeding a build the writes in its own downlink form and reading back what the ground reads. Both
builds are also flown on one stimulus, each on its own flight software, and what the ground reads
from each is compared.
"""

import json
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple, Protocol, cast

import numpy as np
import pytest

from conftest import _parameters
from fsw.codegen.deployment import configuration_model, contract_model
from fsw.codegen.fpp_model import Instance
from fsw.codegen.members import members
from fsw.mock import MOCK
from fsw.mock.actuator.actuator import Actuator
from fsw.mock.mock_gnc import Sink, Source
from fsw.python import FrameRunner
from ground import parameters
from ground.conftest import NS, GroundRun, TlmPacker, Write, sends
from ground.fprime_station import FprimeStation, Pins
from ground.radio_edge import RadioEdge
from harness.mission import member_classes
from harness.parity import channel_difference
from lab import Adapter, built

FRAMES = 3
"""Frames each build flies: the first, which carries nav's twice-written channel, and two after it."""

LEVEL = "source.level"
"""An F64 channel of the mock."""

RECEIVED = "sink.received"
"""Another F64 channel of the mock, whose name sorts before `LEVEL`'s."""


class Build(Protocol):
    """A radio edge and the downlink it decodes, made from writes."""

    @property
    def edge(self) -> RadioEdge:
        """The radio edge.

        Returns:
            The edge.
        """
        ...

    def downlink(self, writes: list[Write]) -> object:
        """The raw downlink the build gives for those writes, in one drain.

        Args:
            writes: `(channel, time tag in ns, value)`, in write order.

        Returns:
            What the edge's `decode` takes as one drain.
        """
        ...


class PythonBuild:
    """The Python build: a drain is one entry per write.

    Attributes:
        edge: the frame runner.
    """

    edge: FrameRunner

    def __init__(self, edge: FrameRunner) -> None:
        """Holds the frame runner.

        Args:
            edge: the frame runner.
        """
        self.edge = edge

    def downlink(self, writes: list[Write]) -> object:
        """One entry per write.

        Args:
            writes: `(channel, time tag in ns, value)`, in write order.

        Returns:
            The entries.
        """
        return [((name,), t_ns, (value,)) for name, t_ns, value in writes]


class FprimeBuild:
    """The F´ build: a drain is one `TlmPacket` of the writes.

    Attributes:
        edge: the station.
    """

    edge: FprimeStation

    def __init__(self, edge: FprimeStation) -> None:
        """Holds the station and a packer on its dictionary.

        Args:
            edge: the station, on no deployment.
        """
        self.edge = edge
        self._packer = TlmPacker(edge.dictionary)

    def downlink(self, writes: list[Write]) -> object:
        """One packet of the writes; none for no write.

        Args:
            writes: `(channel, time tag in ns, value)`, in write order.

        Returns:
            The packets and their sizes.
        """
        return self._packer.downlink([self._packer.packet(writes)] if writes else [])


@pytest.fixture(params=["python", "fprime"])
def build(request: pytest.FixtureRequest, tmp_path: Path) -> Build:
    """Each build in turn, on the `MockFrame` dictionary.

    Args:
        request: the build's name.
        tmp_path: where the Python build's record is written.

    Returns:
        The build.
    """
    record = tmp_path / "run_0000.prm.json"
    record.write_text(json.dumps({"MockFrame.source": {"gain": 2.5}, "MockFrame.sink": {"offset": 0.25}}))
    runner = FrameRunner("MockFrame", record, (Source, Sink), contract=MOCK)
    if request.param == "python":
        return PythonBuild(runner)
    return FprimeBuild(FprimeStation(cast("Pins", ModuleType("no_deployment")), runner.dictionary))


class TestDecodeContract:
    """What `decode` gives, whichever build's downlink it reads."""

    @pytest.fixture(autouse=True)
    def _build(self, build: Build) -> None:
        """Holds the build under test.

        Args:
            build: the build.
        """
        self.build = build

    def test_every_write_comes_back_with_its_int64_tag_and_value(self) -> None:
        """A channel's writes come back as int64 ns tags and values, one row per write."""
        drain = self.build.downlink([(LEVEL, 2 * NS, 1.5), (RECEIVED, 3 * NS, 4.0)])

        decoded = self.build.edge.decode([drain])

        assert set(decoded) == {LEVEL, RECEIVED}, "each channel written is decoded, and no other"
        assert decoded[LEVEL].times.dtype == np.int64, "time tags are int64"
        assert decoded[LEVEL].times.tolist() == [2 * NS], "the tag is the write's, in ns"
        assert decoded[LEVEL].values.tolist() == [1.5], "the value is the write's"
        assert decoded[RECEIVED].times.tolist() == [3 * NS], "another channel keeps its own tag"
        assert decoded[RECEIVED].values.tolist() == [4.0], "another channel keeps its own value"

    def test_names_keeps_those_channels_and_no_other(self) -> None:
        """`names` keeps the channels named, whatever their place in the drain."""
        drain = self.build.downlink([(LEVEL, NS, 1.0), (RECEIVED, NS, 2.0)])

        decoded = self.build.edge.decode([drain], [RECEIVED])

        assert list(decoded) == [RECEIVED], "only the named channel is decoded"
        assert decoded[RECEIVED].values.tolist() == [2.0], "the named channel keeps its value"

    def test_several_drains_decode_together_oldest_first(self) -> None:
        """A channel's writes across drains come back in the order the drains are given."""
        first = self.build.downlink([(LEVEL, NS, 1.0)])
        second = self.build.downlink([(LEVEL, 2 * NS, 2.0)])

        writes = self.build.edge.decode([first, second])[LEVEL]

        assert writes.times.tolist() == [NS, 2 * NS], "the older drain's tag comes first"
        assert writes.values.tolist() == [1.0, 2.0], "the older drain's value comes first"

    def test_an_empty_drain_adds_nothing_and_no_drain_decodes_to_nothing(self) -> None:
        """An empty drain among others adds no write; only empty drains, or none, give `{}`."""
        empty = self.build.downlink([])
        full = self.build.downlink([(LEVEL, NS, 1.0)])

        among = self.build.edge.decode([empty, full, empty])

        assert among[LEVEL].values.tolist() == [1.0], "empty drains leave the writes around them"
        assert self.build.edge.decode([empty, empty]) == {}, "empty drains decode to no channel"
        assert self.build.edge.decode([]) == {}, "no drain decodes to no channel"

    def test_the_channels_are_keyed_in_the_order_of_their_first_write_across_drains(self) -> None:
        """Channels whose names sort opposite to their first writes are keyed by first write."""
        first = self.build.downlink([(LEVEL, NS, 1.0)])
        second = self.build.downlink([(RECEIVED, 2 * NS, 2.0), (LEVEL, 2 * NS, 3.0)])

        assert list(self.build.edge.decode([first, second])) == [LEVEL, RECEIVED], "oldest first write first"
        assert list(self.build.edge.decode([second, first])) == [RECEIVED, LEVEL], "the drains' order decides it"


class Flown(NamedTuple):
    """A build's flight software, booted, and the ground's radio edge to it.

    Attributes:
        edge: the radio edge.
        tick: steps the flight software one frame, `(t_ns, messages_by_role)`.
    """

    edge: RadioEdge
    tick: Callable[[int, dict[str, Any]], Any]


@pytest.fixture(params=["python", "fprime"])
def flown(request: pytest.FixtureRequest, tmp_path: Path) -> Flown:
    """Each build's `MockActuation`, booted; the F´ build skips unbuilt.

    Args:
        request: the build's name.
        tmp_path: where the Python build's record is written.

    Returns:
        The build's edge and its tick.
    """
    if request.param == "fprime":
        adapter, station = request.getfixturevalue("mock_actuation_adapter")
        return Flown(station, adapter.tick)
    record = tmp_path / "run_0000.prm.json"
    record.write_text(json.dumps({"MockActuation.actuator": {}}))
    runner = FrameRunner("MockActuation", record, (Actuator,), contract=MOCK)
    runner.boot()
    return Flown(runner, runner.tick)


class TestBothBuildsDownlinkAlike:
    """What the ground reads from each build flying one stimulus."""

    def test_a_channel_written_twice_in_a_frame_downlinks_its_last_write(self, flown: Flown) -> None:
        """`actuator.tally` comes down once per frame, at its last write, whatever wrote it.

        `actuator.mark` counts one, as a step does. A mark is uplinked before each of two ticks, and
        the mock steps at the first only, so the first frame writes the tally twice and the second
        once. The tally counts 1, 2, 3 in write order, and the ground reads 2 then 3.

        Args:
            flown: the build.
        """
        for tick in (1, 2):
            flown.edge.uplink("actuator.mark", {}, tick)
            flown.tick(tick * NS, {})

        times, tallies = flown.edge.decode([flown.edge.telemetry()], ["actuator.tally"])["actuator.tally"]

        assert times.tolist() == [NS, 2 * NS], "one write per frame, at its frame's tag"
        assert tallies.tolist() == [2, 3], "the frame's last write"


class TestBothBuildsAnswerAlike:
    """What a `Ground` logs of a command it sends to each build."""

    def test_a_command_the_ground_sends_is_logged_alike_on_both_builds(self, flown: Flown) -> None:
        """`actuator.mark` sent at the ground's first tick is answered `OK` by the end of the next frame.

        Args:
            flown: the build.
        """
        run = GroundRun(flown.edge, sends("actuator.mark"))

        flown.tick(NS, {})
        run.tick(1)

        assert run.ground.command_log == [
            {
                "t_s": 0.0,
                "name": "actuator.mark",
                "args": {},
                "context": 1,
                "response": "OK",
                "response_t_s": 1.0,
                "reason": None,
            }
        ], "the command is logged as sent, answered OK a frame later"


class TestBothBuildsDownlinkTheGnc:
    """What the ground reads from each build of a configuration flying one stimulus."""

    @pytest.fixture(autouse=True)
    def _flown(
        self,
        fprime_configuration: str,
        algorithm_instances: Callable[[str], tuple[Instance, ...]],
        messages_by_role: dict[str, Any],
        tmp_path: Path,
    ) -> None:
        """Flies both builds of the configuration on one record and one stimulus, and keeps the channels' decodes.

        The record gives each parameter the next of 0.5, 1.5, 2.5, ..., so a float channel the members
        compute from them is not zero, and the arrange ends by checking one is.

        Args:
            fprime_configuration: the configuration.
            algorithm_instances: each configuration's algorithm instances.
            messages_by_role: a message for each sensor role the configuration takes.
            tmp_path: where the record is written.
        """
        if not built(fprime_configuration):
            pytest.skip(f"the F´ build of {fprime_configuration} is absent; run `just fsw`")
        contract = contract_model()
        prm_record = parameters.write(
            {
                instance.name: _parameters(contract, instance.component, lambda count: [n + 0.5 for n in range(count)])
                for instance in algorithm_instances(fprime_configuration)
            },
            tmp_path / "run_0000.prm.json",
        )
        model = configuration_model(fprime_configuration)
        self.channels = [
            f"{instance.name.split('.', 1)[1]}.{channel.name}"
            for group in members(model, fprime_configuration).values()
            for instance in group
            for channel in model.components[instance.component].channels
        ]
        python = FrameRunner(fprime_configuration, prm_record, member_classes(fprime_configuration))
        adapter = Adapter(fprime_configuration, prm_record)
        fprime = FprimeStation(adapter, adapter.dictionary)
        python.boot()
        adapter.boot()
        for frame in range(1, FRAMES + 1):
            python.tick(frame * NS, messages_by_role)
            adapter.tick(frame * NS, messages_by_role)
        self.decoded = {
            "python": python.decode([python.telemetry()], self.channels),
            "fprime": fprime.decode([fprime.telemetry()], self.channels),
        }
        floats = [writes.values for writes in self.decoded["python"].values() if writes.values.dtype.kind == "f"]
        assert all(np.isfinite(values).all() for values in floats), "the stimulus keeps every float channel finite"
        assert not floats or any(np.any(values != 0) for values in floats), "the stimulus makes a float channel nonzero"

    def test_each_gnc_channel_downlinks_alike_on_both_builds(self) -> None:
        """Both builds write the same channels, as many times and at the same times, with values within rounding."""
        python, fprime = self.decoded["python"], self.decoded["fprime"]

        assert python, "the configuration's channels come down"
        assert {name: writes.times.tolist() for name, writes in fprime.items()} == {
            name: writes.times.tolist() for name, writes in python.items()
        }, "the builds write the same channels, as many times and at the same time tags"
        differing = {
            name: difference
            for name, writes in python.items()
            if (difference := channel_difference(writes.values, fprime[name].values))
        }
        assert not differing, f"values that differ beyond rounding: {differing}"
