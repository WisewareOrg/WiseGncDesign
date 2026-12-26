"""The ground: a Basilisk module that runs a scenario's procedure against the radio edge.

The procedure is an `async def` driven on simulated time by the module's own loop, with no event
loop and no wall clock: each `await` yields, and each tick resumes the coroutine until it waits
again. The module also records every telemetry write and every event the radio edge reports, with the
flight software's time tag, and every command with its response, so one recorder serves every build. Downlinks
are kept raw during the run and decoded when a value is read, each channel in one batch.
"""

from collections.abc import Callable, Coroutine, Generator
from pathlib import Path
from types import FunctionType
from typing import Any

import numpy as np
from Basilisk.architecture import sysModel

from ground.radio_edge import RadioEdge

__all__ = ["CommandFailedError", "Ground"]

_NANOSECONDS_PER_SECOND = 1e9


class CommandFailedError(Exception):
    """A command the flight software answered with anything but `OK`.

    Attributes:
        name: `<instance>.<command>`.
        response: the response's name in the dictionary's `Fw.CmdResponse`.
        reason: why the flight software refused it, when it said, else `None`.
    """

    name: str
    response: str
    reason: str | None

    def __init__(self, name: str, response: str, reason: str | None = None) -> None:
        """Holds the command, its response and the reason given.

        Args:
            name: `<instance>.<command>`.
            response: the response's name.
            reason: why the flight software refused it, when it said.
        """
        super().__init__(f"{name} was answered {response}" + (f": {reason}" if reason else ""))
        self.name, self.response, self.reason = name, response, reason


class _Tick:
    """What a procedure awaits to resume at the next tick.

    Attributes:
        until: what the procedure waits for, in words, such as `t = 60.0 s`.
    """

    until: str

    def __init__(self, until: str) -> None:
        """Holds what the procedure waits for.

        Args:
            until: what the procedure waits for, in words.
        """
        self.until = until

    def __await__(self) -> Generator["_Tick", None, None]:
        """Yields once, to the ground's loop.

        Yields:
            _Tick: itself.
        """
        yield self


class Ground(sysModel.SysModel):
    """Runs a scenario's procedure against the radio edge, and records what crosses it.

    The simulation runs the module every `period_s`, a whole multiple of the flight software's
    period, after the flight software at each instant. Once the procedure returns, the module
    calls `stop` and is not run again; the flight goes on, and `telemetry_datasets` takes every
    write and event the radio edge still holds.

    Attributes:
        period_s: s, the period of the task the simulation runs this module in.
        failure: the procedure's exception, kept whole, else `None`.
        command_log: one entry per command sent: `t_s`, `name`, `args`, `context`, `response`
            (the response's name, `None` until answered), `response_t_s` and `reason` (why the
            flight software refused it, when it said, else `None`).
    """

    period_s: float
    failure: BaseException | None
    command_log: list[dict[str, Any]]

    def __init__(
        self,
        procedure: Callable[["Ground"], Coroutine[Any, Any, None]],
        edge: RadioEdge,
        truth: Callable[[], dict[str, np.ndarray]],
        stop: Callable[[], None],
        *,
        period_s: float | None = None,
    ) -> None:
        """Holds the procedure, the radio edge, the stand-in for tracking and what stops the module.

        Args:
            procedure: the scenario's `async def`, called with this ground when the run starts.
            edge: the flight software's radio edge.
            truth: reads the vehicle's true state now, the stand-in for tracking.
            stop: stops the simulation running this module, called once the procedure returns.
            period_s: s, the module's period; the flight software's when `None`.

        Raises:
            ValueError: naming both periods, when `period_s` is not a whole multiple of the flight
                software's.
        """
        super().__init__()
        self.period_s = edge.period_s if period_s is None else period_s
        ground_ns = round(self.period_s * _NANOSECONDS_PER_SECOND)
        fsw_ns = round(edge.period_s * _NANOSECONDS_PER_SECOND)
        if ground_ns < fsw_ns or ground_ns % fsw_ns:
            raise ValueError(
                f"the ground's period {self.period_s} s is not a whole multiple of the flight"
                f" software's {edge.period_s} s"
            )
        self._procedure, self._edge, self._truth, self._stop = procedure, edge, truth, stop
        self._coroutine: Coroutine[Any, Any, None] | None = None
        self._now_ns = 0
        self._context = 0
        self._answers: dict[int, tuple[str, str | None]] = {}
        self._waiting = _Tick("its first tick")
        self._downlinks: list[Any] = []
        self._latest: dict[str, tuple[int, Any]] = {}
        self.failure = None
        self.command_log = []

    @property
    def now_s(self) -> float:
        """s, the simulation time of the tick being run."""
        return self._now_ns / _NANOSECONDS_PER_SECOND

    async def sleep(self, duration_s: float) -> None:
        """Waits until the first tick at or after `duration_s` from now.

        Args:
            duration_s: s, how long to wait.
        """
        wake_ns = self._now_ns + round(duration_s * _NANOSECONDS_PER_SECOND)
        while self._now_ns < wake_ns:
            await _Tick(f"t = {wake_ns / _NANOSECONDS_PER_SECOND} s")

    async def until(self, condition: FunctionType, *, timeout_s: float) -> None:
        """Waits until `condition` holds, checking now and then at each tick.

        A `TimeoutError` names the condition by its file and line, and the time when `condition`
        still fails at the first tick at or after `timeout_s` from now.

        Args:
            condition: reads the ground's view of the flight software.
            timeout_s: s, how long to wait.
        """
        code = condition.__code__
        named = f"at {Path(code.co_filename).name}:{code.co_firstlineno}"
        await self._until(condition, timeout_s, f"the condition {named} holds")

    async def _until(self, condition: Callable[[], bool], timeout_s: float, what: str) -> None:
        """Waits until `condition` holds, checking now and then at each tick.

        Args:
            condition: reads the ground's view of the flight software.
            timeout_s: s, how long to wait.
            what: what `condition` means, in words, for the messages.

        Raises:
            TimeoutError: naming `what` and the time, when `condition` still fails at the first
                tick at or after `timeout_s` from now.
        """
        deadline_ns = self._now_ns + round(timeout_s * _NANOSECONDS_PER_SECOND)
        until = f"{what}, by t = {deadline_ns / _NANOSECONDS_PER_SECOND} s"
        while not condition():
            if self._now_ns >= deadline_ns:
                raise TimeoutError(f"timed out at t = {self.now_s} s waiting until {until}")
            await _Tick(until)

    async def send(self, name: str, *, timeout_s: float = 5.0, **args: object) -> None:
        """Uplinks a command, its arguments typed by the dictionary, and waits for its response.

        A `TimeoutError` names the command and the time when no response has come by the first tick
        at or after `timeout_s` from now. A command the dictionary cannot type raises at once, as
        `Dictionary.arguments` does, and nothing goes up. The command log keeps the arguments as
        given.

        Args:
            name: `<instance>.<command>`, as the dictionary names it.
            timeout_s: s, how long to wait for the response.
            **args: the command's arguments by parameter name.

        Raises:
            CommandFailedError: the response is not `OK`.
        """
        typed = self._edge.dictionary.arguments(name, args)
        self._context += 1
        context = self._context
        entry: dict[str, Any] = {
            "t_s": self.now_s,
            "name": name,
            "args": {param: np.asarray(value).tolist() for param, value in args.items()},
            "context": context,
            "response": None,
            "response_t_s": None,
            "reason": None,
        }
        self.command_log.append(entry)
        self._edge.uplink(name, typed, context)
        await self._until(lambda: context in self._answers, timeout_s, f"{name} is answered")
        entry["response"], entry["reason"] = self._answers.pop(context)
        entry["response_t_s"] = self.now_s
        if entry["response"] != "OK":
            raise CommandFailedError(name, entry["response"], entry["reason"])

    def tlm(self, name: str) -> object:
        """One channel's latest write.

        A name the dictionary has no coded channel of raises `KeyError`, as `Dictionary.channel` does,
        so a mistyped channel fails rather than reading `None` forever. Each drain is decoded at most once per
        channel read.

        Args:
            name: `<instance>.<channel>`.

        Returns:
            The value, as the run file records it, or `None` before the channel is written.
        """
        channel = self._edge.dictionary.channel(name)
        searched, value = 0, None
        fresh = self._downlinks[searched:]
        if fresh:
            decoded = self._edge.decode(fresh, [channel.name])
            if channel.name in decoded:
                value = decoded[channel.name].values[-1]
            self._latest[channel.name] = (len(self._downlinks), value)
        return value

    def truth(self) -> dict[str, np.ndarray]:
        """The vehicle's true state now, the stand-in for tracking.

        Returns:
            The state as the vehicle's tracking reads it.
        """
        if not hasattr(self, "_seed_truth"):
            self._seed_truth = self._truth()
        return self._seed_truth

    def Reset(  # noqa: N802 -- Basilisk's SysModel method name
        self,
        CurrentSimNanos: int,  # noqa: N803 -- Basilisk's SysModel argument name
    ) -> None:
        """Starts the procedure, which runs to its first wait at the first tick.

        Args:
            CurrentSimNanos: ns, the reset time, as Basilisk passes it.

        Raises:
            BaseException: what calling the procedure raised, kept whole in `failure`.
        """
        self._now_ns = CurrentSimNanos
        try:
            self._coroutine = self._procedure(self)
        except BaseException as error:
            self.failure = error
            raise

    def UpdateState(  # noqa: N802 -- Basilisk's SysModel method name
        self,
        CurrentSimNanos: int,  # noqa: N803 -- Basilisk's SysModel argument name
    ) -> None:
        """Takes the radio edge's responses and telemetry, and runs the procedure to its next wait.

        Args:
            CurrentSimNanos: ns, the current simulation time, as Basilisk passes it.

        Raises:
            BaseException: the procedure's exception, kept whole in `failure`.
        """
        self._now_ns = CurrentSimNanos
        try:
            self._answers.update((context, (response, reason)) for context, response, reason in self._edge.responses())
            if self._coroutine is not None:
                self._downlinks.append(self._edge.telemetry())
                try:
                    self._waiting = self._coroutine.send(None)
                except StopIteration:
                    self._coroutine = None
                    self._stop()
        except BaseException as error:
            self.failure = error
            raise

    def ensure_returned(self) -> None:
        """Checks that the procedure returned within the flight.

        Raises:
            TimeoutError: naming what the procedure still waited for when the flight ended.
        """
        if self._coroutine is not None:
            raise TimeoutError(
                f"the flight ended at t = {self.now_s} s with the procedure waiting until {self._waiting.until}"
            )

    def telemetry_datasets(self) -> dict[str, tuple[np.ndarray, str]]:
        """Every telemetry write and event the radio edge reports, as run-file datasets, channels decoded in batches.

        The downlink the radio edge still holds is taken first, so a write after the module's last
        tick is recorded too.

        Returns:
            For each channel written at least once, `tlm/<instance>.<channel>` to its values and
            units, and `tlm_t/<instance>.<channel>` to each write's flight software time tag in s;
            when the radio edge reported any event, the `events/` datasets `harness.runs.read_run`
            describes.
        """
        self._downlinks.append(self._edge.telemetry())
        datasets = {}
        for name, (times, values) in self._edge.decode(self._downlinks).items():
            datasets[f"tlm/{name}"] = (values, self._edge.dictionary.telemetry_channel(name).units)
            datasets[f"tlm_t/{name}"] = (times / _NANOSECONDS_PER_SECOND, "s")
        if events := self._edge.events(self._downlinks):
            t_ns, names, severities, texts = zip(*events, strict=True)
            datasets["events/t_s"] = (np.array(t_ns) / _NANOSECONDS_PER_SECOND, "s")
            datasets["events/name"] = (np.array(names), "")
            datasets["events/severity"] = (np.array(severities), "")
            datasets["events/text"] = (np.array(texts), "")
        return datasets
