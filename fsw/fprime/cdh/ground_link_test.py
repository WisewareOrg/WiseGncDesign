"""GroundLink, the deployment's radio driver, hands an uplink to the dispatcher in reads of at most one pool buffer.

`GroundLink.hpp`: an uplink of any size arrives as reads of at most `READ_BYTES` bytes, oldest first, each in a buffer
from the comms pool, and a frame may span reads. Reached through a booted copy of the deployment, where the pool and
the com stub GroundLink talks to are real; F´'s buffer manager hands a zero-size request a buffer that is not valid,
which ends the flight. The bytes before the frame are idle fill, which F´'s accumulator discards. Skipped without the
deployment `just fsw` builds.
"""

import pytest

from conftest import WiredCopy
from fsw.codegen.deployment import configuration_model
from ground.conftest import NS, TlmPacker

NO_OP = "cmdDisp.CMD_NO_OP"
"""F´'s CommandDispatcher's no-op command, which takes no argument and completes."""

ENDS = {"cmdDisp.OpCodeCompleted", "cmdDisp.OpCodeError"}
"""The dispatcher's events that end a command."""


@pytest.mark.parametrize(
    ("reads", "extra"), [(0, 0), (1, 0), (1, 1)], ids=["empty", "exactly-one-read", "one-byte-into-a-second-read"]
)
def test_an_uplink_reaches_the_dispatcher_whole_in_reads_of_at_most_one_pool_buffer(
    wired_copy: WiredCopy, reads: int, extra: int
) -> None:
    """A command ending an uplink of `reads` whole reads and `extra` bytes is answered once, wherever its frame falls.

    An uplink of nothing, or of exactly `READ_BYTES`, needs no read past the whole ones, and one a byte over needs one,
    in which the frame, the uplink's last, spans the two.

    Args:
        wired_copy: the test's booted copy wired to the bus, with its station.
        reads: the whole reads the uplink fills.
        extra: the bytes it runs past them.
    """
    read_bytes = int(configuration_model(wired_copy.configuration).constants["ComFprimeConfig.BuffMgr.commsBuffSize"])
    size = reads * read_bytes + extra
    frame = TlmPacker(wired_copy.station.dictionary).frames([wired_copy.station.encode_command(NO_OP, {})])
    uplink = bytes(size - len(frame)) + frame if size else b""
    assert len(uplink) == size, f"the uplink is {len(uplink)} bytes, not the row's {size}"

    wired_copy.fsw.uplink(uplink)
    wired_copy.step(NS)

    ended = [event.name for event in wired_copy.events() if event.name in ENDS]
    expected = ["cmdDisp.OpCodeCompleted"] if size else []
    assert ended == expected, f"the dispatcher ended {ended}, expected {expected}"
