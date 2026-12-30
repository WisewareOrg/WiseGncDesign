#!/usr/bin/env -S uv run --script
# /// script
# dependencies = []
# ///
"""Queue test runs so one runs at a time on the machine.

Agents never start a suite alongside each other, or alongside a test process started outside the lock, such as one
started by hand, and never start one while memory is short.

As a PreToolUse hook on Bash|Monitor it never allows, and denies only when the lock directory is not the user's own.
A command that calls pytest, executes a notebook (jupytext/nbconvert --execute, papermill), or names a just recipe
whose body does either, is rewritten through updatedInput to run inside::

    { guard-tests.py wait 9 || exit $?
    <original command>
    } 9>|/tmp/claude-$UID/test-run.lock

so the calling shell holds an flock on the lock file for exactly as long as the command and anything it starts keep
the descriptor open. The group runs in the calling shell, so cd, &&, pipes and env prefixes behave as typed. Every
other command passes untouched.

``guard-tests.py wait FD [SECONDS]`` is that first line: it takes the lock on FD, then waits while a test process
started outside the lock is running or MemAvailable is under the floor. Both waits share one budget of SECONDS
(default 1800); past it the command does not run and exits 75 with the reason. The lock belongs to the open file
description the calling shell holds, so it outlives this process and the uv process that starts it. A Bash call that
reaches its tool timeout while queued moves to the background and keeps waiting. The kernel drops the lock with the
descriptor, so a refused or killed wait leaves nothing behind.

The hook returns no permissionDecision, so permission rules see the rewritten command, and an "allow" would approve it
past them. Claude Code evaluates permission rules against the input the hook returns, so in auto mode a rewritten call
its review has not covered can be refused. Re-issuing the rewritten command exactly runs it: the command then already
carries the wrapper's first line, passes untouched, and is never wrapped twice.

The hook never exits 2. A failure or a timeout lets the command run as typed, unqueued.

The metadata block above declares no dependencies so that uv runs this file in its own cached environment. Without the
block, uv syncs the project and writes uv.lock on every call.
"""

import contextlib
import fcntl
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

LOCK_FD = 9
# A fixed path, not TMPDIR's: one lock for every session on the host; mode 0700, refused unless an owned directory.
STATE_DIR = f"/tmp/claude-{os.geteuid()}"  # noqa: S108 -- one lock for every session on the host, as above
LOCK_PATH = f"{STATE_DIR}/test-run.lock"
FLOOR_KIB = 6 * 1024 * 1024
DEFAULT_BUDGET_S = 1800
POLL_S = 5
RUNNING = re.compile(r"/bin/pytest|-m pytest|py\.test|papermill|nbconvert.*--execute|jupytext.*--execute")
CALLS_TESTS = re.compile(
    r"(^|[^A-Za-z0-9_-])(pytest|py\.test|papermill)([^A-Za-z0-9_-]|$)|(jupytext|nbconvert).*--execute", re.DOTALL
)
SHELL_COMM = re.compile(r"(ba|z|da)?sh")


def wrapper_first_line() -> str:
    """Return the first line of the wrapper, as written into a command and compared against it.

    Returns:
        The line that runs this file's wait mode on the lock descriptor.
    """
    return f"{{ {shlex.quote(os.path.abspath(__file__))} wait {LOCK_FD} || exit $?"


def calls_tests_lines(text: str) -> bool:
    """Match CALLS_TESTS against a recipe body line by line, as grep -E does.

    Args:
        text: The output of ``just --show``.

    Returns:
        True if any line calls a test run.
    """
    return any(CALLS_TESTS.search(line) for line in text.split("\n"))


def recipe_runs_tests(before: list[str], word: str, cwd: str) -> bool:
    """Ask just whether a recipe's body runs tests.

    The words before the recipe are passed to just as its own arguments. Failing to start just, a cwd that does not
    exist, or a non-zero exit counts as no match.

    Args:
        before: Every word seen since the last ``just``, flags included.
        word: The candidate recipe name.
        cwd: The directory to run just in; empty means the current one.

    Returns:
        True if the recipe body calls a test run.
    """
    try:
        done = subprocess.run(
            ["just", *before, "--show", word],
            cwd=cwd or ".",
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return False
    return done.returncode == 0 and calls_tests_lines(done.stdout.decode(errors="replace"))


def just_names_test_recipe(cmd: str, cwd: str) -> bool:
    """Scan the first line of a command for a just recipe that runs tests.

    Each of ``; & | ( )`` becomes a separator, and a word ending ``just`` starts a scan that a separator ends. During
    a scan every word that does not start with ``-`` is tried as a recipe, and every word is then added to the words
    before the next one.

    Args:
        cmd: The command text.
        cwd: The payload's working directory.

    Returns:
        True if a scanned recipe runs tests.
    """
    first_line = cmd.split("\n", 1)[0]
    words = [w for w in re.split(r"[ \t\n]+", re.sub(r"[;&|()]", " ; ", first_line)) if w]
    before: list[str] = []
    in_just = False
    for word in words:
        if word == "just" or word.endswith("/just"):
            in_just = True
            before = []
        elif word == ";":
            in_just = False
        elif in_just:
            if not word.startswith("-") and recipe_runs_tests(before, word, cwd):
                return True
            before.append(word)
    return False


def is_test_run(cmd: str, cwd: str) -> bool:
    """Decide whether a command is a test run.

    The whole command is matched as one string with ``.`` crossing newlines, as bash's ``=~`` does, and a recipe body
    is matched line by line; both use the same pattern.

    Args:
        cmd: The command text.
        cwd: The payload's working directory.

    Returns:
        True if the command calls tests directly or through a just recipe.
    """
    return bool(CALLS_TESTS.search(cmd)) or just_names_test_recipe(cmd, cwd)


def state_dir_is_ours() -> bool:
    """Create the state directory if missing, then say whether it is a directory this user owns.

    Returns:
        False if it is a link or is not owned by this user, or cannot be examined.
    """
    if not os.path.isdir(STATE_DIR):
        with contextlib.suppress(OSError):
            os.mkdir(STATE_DIR, 0o700)
    try:
        return os.stat(STATE_DIR).st_uid == os.geteuid() and not os.path.islink(STATE_DIR)
    except OSError:
        return False


def hook() -> int:
    """Run hook mode: read one PreToolUse payload on stdin and print the decision.

    Returns:
        The exit status, always 0.
    """
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    tool_input = payload.get("tool_input") or {}
    cmd = tool_input.get("command") or ""
    cwd = payload.get("cwd") or ""
    prefix = wrapper_first_line()
    if cmd.startswith(prefix + "\n") or not is_test_run(cmd, cwd):
        return 0
    if not state_dir_is_ours():
        reason = f"{STATE_DIR} is not a directory this user owns, so the test lock cannot live there."
        output = {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    else:
        wrapped = f"{prefix}\n{cmd}\n}} {LOCK_FD}>|{shlex.quote(LOCK_PATH)}"
        output = {"hookEventName": "PreToolUse", "updatedInput": {**tool_input, "command": wrapped}}
    print(json.dumps({"hookSpecificOutput": output}, separators=(",", ":")))
    return 0


def ancestors() -> set[int]:
    """Collect this process and its ancestors up to pid 1.

    The walk reads ``status``, not ``stat``, because ``comm`` in ``stat`` can hold spaces and parentheses.

    Returns:
        The pids, this process included, pid 1 excluded.
    """
    found: set[int] = set()
    pid = os.getpid()
    while pid > 1:
        found.add(pid)
        try:
            status = Path(f"/proc/{pid}/status").read_text(errors="replace")
        except OSError:
            break
        parent = re.search(r"^PPid:\s*(\d+)", status, re.MULTILINE)
        pid = int(parent.group(1)) if parent else 0
    return found


def foreign_processes() -> list[str]:
    """List test processes not started through the lock.

    Ancestors are excluded because they are the queued command's own chain. Shells are excluded because a shell's
    argv carries a queued command's text, not a running test.

    Returns:
        One ``<pid> <first 150 characters of the command line>`` entry per process, by pid.
    """
    mine = ancestors()
    found = []
    for pid in sorted(int(name) for name in os.listdir("/proc") if name.isdigit()):
        if pid in mine:
            continue
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
            cmdline = raw.decode(errors="replace").replace("\0", " ")
            if not RUNNING.search(cmdline):
                continue
            comm = Path(f"/proc/{pid}/comm").read_text(errors="replace").rstrip("\n")
        except OSError:
            continue
        if SHELL_COMM.fullmatch(comm):
            continue
        found.append(f"{pid} {cmdline.rstrip()[:150]}")
    return found


def mem_available_kib() -> int:
    """Read MemAvailable.

    Returns:
        The figure in KiB, 0 if the line is missing.
    """
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable"):
            return int(line.split()[1])
    return 0


class BudgetSpentError(Exception):
    """Raised by the alarm handler when the lock wait runs out of budget."""


def raise_budget_spent(_signum: int, _frame: object) -> None:
    """Signal handler that ends a blocked lock wait.

    Args:
        _signum: The signal number.
        _frame: The interrupted frame.

    Raises:
        BudgetSpentError: Always.
    """
    raise BudgetSpentError


def give_up(reason: str, budget: int) -> int:
    """Refuse to run the command: print the reason and return the temporary-failure status.

    Args:
        reason: Why the wait ended.
        budget: The budget in seconds, as given to the wait.

    Returns:
        ``os.EX_TEMPFAIL`` (75).
    """
    print(
        f"test lock: {reason} after {budget} s; this command did not run. Retry it; nothing needs cleaning up.",
        file=sys.stderr,
    )
    return os.EX_TEMPFAIL


def take_lock(fd: int, budget: int) -> bool:
    """Take the exclusive lock on fd, waiting up to the budget.

    The wait is bounded with SIGALRM, as flock(1)'s ``-w`` does. ``alarm(0)`` cancels the alarm instead of firing
    it, so a budget of 0 gives up at once without blocking.

    Args:
        fd: The inherited lock descriptor.
        budget: The budget in seconds.

    Returns:
        True once the lock is held, False if the budget ran out first.
    """
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(f"test lock: another test run holds {LOCK_PATH}; queued for up to {budget} s", file=sys.stderr)
        if budget <= 0:
            return False
        signal.signal(signal.SIGALRM, raise_budget_spent)
        signal.alarm(budget)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
        except (BudgetSpentError, OSError):
            return False
        finally:
            signal.alarm(0)
    return True


def wait(fd: int, budget: int) -> int:
    """Run wait mode: take the lock, then wait for foreign test processes and memory within one budget.

    Args:
        fd: The inherited lock descriptor.
        budget: The budget in seconds, counted from the start of this process on a monotonic clock.

    Returns:
        0 when the command may run, 75 when the budget is spent.
    """
    start = time.monotonic()
    if not take_lock(fd, budget):
        return give_up("still held", budget)
    told = False
    while True:
        others = foreign_processes()
        available = mem_available_kib()
        if not others and available >= FLOOR_KIB:
            return 0
        if time.monotonic() - start >= budget:
            if others:
                return give_up(f"a test process outside the lock is still running: {' | '.join(others)}", budget)
            return give_up(
                f"only {available // 1024} MiB still available, under the {FLOOR_KIB // 1024} MiB floor", budget
            )
        if not told:
            waiting_for = "\n".join(others) or f"{available // 1024} MiB free memory to reach the floor"
            print(f"test lock: waiting for {waiting_for}", file=sys.stderr)
            told = True
        time.sleep(POLL_S)


def main() -> int:
    """Dispatch on the arguments: ``wait FD [SECONDS]`` runs wait mode, none runs hook mode.

    Returns:
        The exit status.
    """
    if sys.argv[1:2] == ["wait"]:
        return wait(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_BUDGET_S)
    return hook()


if __name__ == "__main__":
    sys.exit(main())
