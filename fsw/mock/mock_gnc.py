"""The test mock algorithms `MockGnc.Source` and `MockGnc.Sink`, as a notebook gives an algorithm.

Their Python twins log what they are given, in `LOG`, and write what the tests need. The component
tuples they build resolve once `fsw.codegen.fpp_types.load(MOCK)` has run.
"""

from typing import Any, Protocol

from fsw.codegen.fpp_tuple import FppTuple
from fsw.codegen.fpp_types import named
from fsw.python.cdh.commands import RefusedError

__all__ = ["LOG", "Sink", "Source"]


class _SourceParameters(Protocol):
    """The source's parameters, as the case's record gives them.

    Attributes:
        gain: the factor on the level.
    """

    gain: float


class _SinkParameters(Protocol):
    """The sink's parameters, as the case's record gives them.

    Attributes:
        offset: what the sink adds to the sample.
    """

    offset: float


class _Sample(Protocol):
    """The source's sample.

    Attributes:
        value: the sample's value.
    """

    value: float


LOG: list[tuple] = []
"""Each call a mock algorithm received, in order: its instance, what it was, what it was given."""


class Source:
    """The mock that runs first: each step it sends its level times its gain, plus the time."""

    def __init__(self, parameters: _SourceParameters) -> None:
        """Logs its parameters, and starts at level 0.

        Args:
            parameters: its instance's parameters, from the case's record.
        """
        LOG.append(("source", "boot", parameters))
        self._gain = parameters.gain
        self._level = 0.0

    def setLevel(  # noqa: N802 -- the F´ command `source.setLevel`, dispatched by name
        self, level: float
    ) -> FppTuple:
        """Sets the level each later sample carries, refusing a negative one.

        Args:
            level: the level.

        Returns:
            The level, written.

        Raises:
            RefusedError: the level is negative.
        """
        if level < 0.0:
            raise RefusedError(f"level {level} is negative")
        LOG.append(("source", "setLevel", level))
        self._level = level
        return named("MockGnc.SourceTelemetry")(level=level)

    def reset(self) -> None:
        """Writes nothing."""

    def step(self, t: float) -> tuple[Any, Any]:
        """Logs the step and sends the sample.

        Args:
            t: s, the time.

        Returns:
            The sample, and the level, written.
        """
        LOG.append(("source", "step", t))
        sample = named("MockGnc.Sample")(value=self._gain * self._level + t)
        return named("MockGnc.SourceOutputs")(sampleOut=sample), named("MockGnc.SourceTelemetry")(level=self._level)


class Sink:
    """The mock that runs second: it writes the sample it receives, offset."""

    def __init__(self, parameters: _SinkParameters) -> None:
        """Logs its parameters.

        Args:
            parameters: its instance's parameters, from the case's record.
        """
        LOG.append(("sink", "boot", parameters))
        self._offset = parameters.offset

    def step(self, t: float, sample: _Sample) -> tuple[Any, Any]:
        """Logs the step and the sample it holds, and writes it offset.

        Args:
            t: s, the time.
            sample: the source's latest sample.

        Returns:
            No output, and the sample received, offset.
        """
        LOG.append(("sink", "step", t, sample))
        written = named("MockGnc.SinkTelemetry")(received=sample.value + self._offset)
        return named("MockGnc.SinkOutputs")(), written
