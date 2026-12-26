"""GroundLink, the deployment's radio driver, hands an uplink to the dispatcher in reads of at most one pool buffer.

`GroundLink.hpp`: an uplink of any size arrives as reads of at most `READ_BYTES` bytes, oldest first, each in a buffer
from the comms pool, and a frame may span reads. Reached through a booted copy of the deployment, where the pool and
the com stub GroundLink talks to are real; F´'s buffer manager hands a zero-size request a buffer that is not valid,
which ends the flight. Skipped without the deployment `just fsw` builds.
"""

import math

import pytest

from conftest import WiredCopy
from fsw.codegen.deployment import configuration_model
from ground.conftest import NS, TlmPacker

LOAD_FILE = "prmDb.PRM_LOAD_FILE"
"""The command that makes a frame of about 256 bytes: its file name is read whole up to 239 bytes."""

LONGEST_NAME = 239
"""The longest file name F´ reads whole, in bytes."""

ENDS = {"cmdDisp.OpCodeCompleted", "cmdDisp.OpCodeError"}
"""The dispatcher's events that end a command."""


def _frame_of(wired_copy: WiredCopy, name_bytes: int) -> bytes:
    """One framed `PRM_LOAD_FILE` whose file name, which names no file in the sandbox, has this many bytes.

    Args:
        wired_copy: the test's booted copy and its station.
        name_bytes: the file name's length.

    Returns:
        The frame.
    """
    packet = wired_copy.station.encode_command(LOAD_FILE, {"fileName": "x" * name_bytes, "merge": "MERGE"})
    return TlmPacker(wired_copy.station.dictionary).frames([packet])


@pytest.mark.parametrize(
    ("reads", "extra"), [(0, 0), (1, 0), (1, 1)], ids=["empty", "exactly-one-read", "one-byte-into-a-second-read"]
)
def test_an_uplink_reaches_the_dispatcher_whole_in_reads_of_at_most_one_pool_buffer(
    wired_copy: WiredCopy, reads: int, extra: int
) -> None:
    """Each command of an uplink of `reads` whole reads and `extra` bytes is answered once, however it falls in reads.

    An uplink of nothing, or of exactly `READ_BYTES`, needs no read past the whole ones, and one a byte over needs one
    in which the last frame spans the two.

    Args:
        wired_copy: the test's booted copy wired to the bus, with its station.
        reads: the whole reads the uplink fills.
        extra: the bytes it runs past them.
    """
    read_bytes = int(configuration_model(wired_copy.configuration).constants["ComFprimeConfig.BuffMgr.commsBuffSize"])
    size = reads * read_bytes + extra
    overhead = len(_frame_of(wired_copy, 0))
    commands = math.ceil(size / (overhead + LONGEST_NAME))
    each, longer = divmod(size - commands * overhead, commands) if commands else (0, 0)
    names = [each + 1] * longer + [each] * (commands - longer)
    frames = b"".join(_frame_of(wired_copy, length) for length in names)
    assert len(frames) == size, f"{commands} commands make {len(frames)} bytes, not the row's {size}"
    assert commands < 10, f"{commands} commands between steps are past the operating limit of 9"

    wired_copy.fsw.uplink(frames)
    wired_copy.step(NS)

    ended = [event.name for event in wired_copy.events() if event.name in ENDS]
    assert len(ended) == commands, f"{len(ended)} of the uplink's {commands} commands were answered: {ended}"
