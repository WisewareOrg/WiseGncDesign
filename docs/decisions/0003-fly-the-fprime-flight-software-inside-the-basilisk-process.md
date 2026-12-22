# 0003 — Fly the F´ flight software inside the Basilisk process

**Status:** accepted
**Decided:** 2026-12-21 (issue 51 two edges design; issue 52 tooling checks; issue 116 one pin for the F´
toolchain; issue 128 Fly F´'s real telemetry downlink)
**Rev:** 5

## Revisions

- **rev 5** — 2026-12-21 — moves the ADR into the org ADR template's shape and revises the decision: an
  F´ assert takes F´'s own fatal route and ends only the worker flying its case, which pytest-xdist
  reports and replaces, in place of an assert that raises in Python; reverses rev 3's assert decision
  (issue 128 Fly F´'s real telemetry downlink).
- **rev 4** — 2026-11-22 — the F´ toolchain is pinned once, by the F´ tag: the lock reads its
  versions from the framework's `requirements.txt`, in place of a hand pin held to them by a test
  (issue 116 one pin for the F´ toolchain).
- **rev 3** — 2026-11-14 — each case flies a fresh copy of the extension, and an F´ assert raises
  in Python, with the checks that support them; corrects rev 2's "an `FW_ASSERT` aborts the
  process" (issue 52 tooling checks); the partitions are ADR 0005 rev 1; reverses rev 2's
  configuration on an F´ port for F´ parameters (ADR 0004 rev 3), which also takes the rejected FSW
  telemetry in Basilisk message structs and the boot(prm_path) check; the lab is ADR 0006 rev 1;
  fetching by tag and the flight's record become consequences, their rejected alternatives standing
  in rev 2, and a flight's end belonging to the scenario moves to the README (issue 85 one decision
  per ADR); the spike's bus driver, named SimHub at `9eccec3`, is named by its job, as this
  repository's is LabBusDriver (issue 63 The lab's bus driver carries bus data into the F´ build).
- **rev 2** — 2026-11-13 — stated timelessly and without naming an algorithm; the command and
  telemetry decisions are ADR 0004 rev 1 (issue 38 commands into the F´ build).
- **rev 1** — 2026-11-12 — first written (issue 31 F´ in Basilisk).

## Question

Where does the F´ flight software run, how does it meet the sim, how does a case get a fresh copy, and
what happens when F´ asserts?

F´ is good flight software in its own right, and its build flies the same missions, scenarios and cases
as the Python build, judged alike. Basilisk only runs and schedules the dynamics: no flight software
telemetry or command is a Basilisk message. The sim must stay fast, and flying the F´ build with F´'s
real ground data system must stay possible. The sim this repository plugs into is WiseDynamics' FSW
host. It gives a build Basilisk messages by role and takes actuator commands back by role, through a
period, a boot and a tick.

The criteria, fixed before any option was judged:

1. A tick finishes before the call returns, and a case reproduces from its seed.
2. The sim stays fast: start-up, build and per-case cost are small against a case's flight.
3. A case's state never leaks into another case.
4. An F´ fault fails its own case, and only that case, and is never flown on.
5. The F´ toolchain has one pin, and a lock update works with no F´ clone and no manual edit.

## Options

Where F´ runs, and how it ticks:

- A separate FSW process bridged over a socket.
- F´'s own timer, with components on OS threads.
- Basilisk's process, ticked on simulated time, with nothing on a thread of its own.

How it is bound to Python:

- fprime-python's autocoder.
- A small hand-written pybind11 module.

How a case gets a fresh state:

- One process per case.
- A reset handler per stateful component.
- A fresh copy of the extension per case, the way a vehicle is power-cycled.

What an F´ assert does:

- Print and return, as F´'s default assert handler does.
- Raise in Python, through a lab hook over F´'s assert adapter.
- Abort at the assert, with `FW_ASSERTIONS_ALWAYS_ABORT`.
- Take F´'s fatal route (a FATAL event, then F´'s fatal handler ends the process), the worker flying
  the case ending alone.
- The same, with a fork per flight that carries F´'s console text into the case's failure.
- A length check in the pins or the bus emulator, in place of the assert.

How the F´ toolchain is pinned:

- Hand-pinning in the project's metadata, held to F´'s pins by a test.
- A constraints file, or a constraints setting, read from F´'s `requirements.txt`.
- Locking the whole `requirements.txt`.
- Reading `requirements.txt` from the F´ clone, in place of fetching it by tag.
- A local package that declares the five tools at the versions of `requirements.txt` at the F´ tag.

## Method

- **Prototype and testing** on branch `spike/two_edges` (2026-11-13): power cycle, and an assert in a
  Release build, against main `6f6276e`, F´ v4.4.2, fpp 3.4.0, pybind11 3.1.0.
- **Prototype, measured from clean checkouts** (2026-11-12, issue 31 F´ in Basilisk, the second spike):
  fprime-python's autocoder against a hand-written module.
- **Experiment** (2026-12-21, issue 128): what pytest, pytest-xdist and the Monte Carlo plugin do when a
  flight process aborts, under `-n 2`, `-n logical` and `-n 0`.
- **Engineering judgement and operating experience** for the toolchain pin (issue 116 one pin for the
  F´ toolchain, 2026-11-22), and for the options no run measured.

## Evidence

**Power cycle: PASS**
([`f618d9e`](https://github.com/WisewareOrg/WiseGncDesign/tree/f618d9eccaa5f196bf552b4dec594ebec87b6d29/spikes/power),
2026-11-13). A fresh copy of the extension per case leaks no state and costs no time.
`spikes/power/run_all.sh`, then `python summarize.py res/*100_gc.log`:

```
res/shared100_gc.log: n=100 time mean 0.288 median 0.286 | rss start 261 end 260 MB, slope -8 kB/case
res/fresh100_gc.log: n=100 time mean 0.282 median 0.281 | rss start 261 end 334 MB, slope 737 kB/case
```

`compare.py` found case 3's command log and 15 datasets bytewise equal flown alone, after case 7,
flown first and third in the sequence 3, 7, 3, and on the shared extension; case 7 differs from case
3, so a leak would have shown as unequal datasets. A copy loaded under the same module name as an
earlier one returned the earlier copy's module, because pybind11 caches a module by name; a unique
name per copy fixed it. The driver did not reproduce the growth issue 49 reports (every case flown
with a ground stays in memory), so that growth was neither counted nor excluded. Not covered: the
copies ran setup at import, so a fresh copy, a parameter path set at boot and PrmDb's load were never
run together.

**An assert in a Release build**
([`9eccec3`](https://github.com/WisewareOrg/WiseGncDesign/tree/9eccec3186d03163ea49a8e99ce1dacdf798a8e8/spikes/fprime),
2026-11-13). A 55-byte push through the spike's bus driver asserted, printed, and delivered a partly
filled struct: F´'s default assert handler prints and returns. Not covered: an assert thrown through F´
into pybind11.

**fprime-python's autocoder** (the second spike of issue 31 F´ in Basilisk, 2026-11-12), measured from
clean checkouts: 443 s to build against 32 s, 0.85 s per case against 0.76 s, no less glue, a clock
that cannot be set from Python, unbound telemetry buffers, and a segfault at exit unless torn down
first.

**A crash in a worker** (issue 128, 2026-12-21; pytest 9.2.0, pytest-xdist 3.9.0, execnet 2.1.2). A
test that wrote a marker to fd 2 and then called `os.abort()` stood in for F´'s FATAL, since a real
SIGABRT from F´ could not be produced without a rebuild:

- Under `-n 2` and `-n logical`, the crashing test failed alone: 1 failed, 16 passed. The tests
  queued behind it on the same worker ran, and xdist replaced the worker.
- The restart budget is `--max-worker-restart`, by default four per worker. With 0, the session
  stopped: 1 failed, 12 passed, 4 not run.
- The Monte Carlo plugin wrote the case's crash record, holding only xdist's line: `worker 'gw1'
  crashed while running 'test_mc.py::test_flight[3]'`. The other 7 cases completed.
- The marker was in neither the failure report nor the crash record: pytest's fd capture discards it
  when the process dies. It appeared only under `-s` or `--capture=sys`, on the terminal.
- Under `-n 0` the abort ended the session with exit 134, and no crash record was written.
- With no hook registered, that Release build, which had no fatal handler, printed F´'s
  assert and ran on.

**The toolchain pin** (issue 116, 2026-11-22). Renovate bumped `fprime-gds` past the version the F´
tag declares and left `main` red, so a hand pin and F´'s pin drift. uv takes no constraints file for
`uv lock`, and its `constraint-dependencies` holds inline specifiers only, so either restates the
versions. The whole `requirements.txt` pins the test runner below this repository's minimum. Reading it
from the F´ clone was built and abandoned: Renovate's checkout has no clone, so every lock update it
made failed.

## Decision

- **F´ runs in Basilisk's process, ticked on simulated time.** Nothing in it runs on a thread of its
  own, so a tick finishes before the call returns and a case reproduces from its seed. The separate
  process needs a tick protocol of its own to lock-step with simulated time, and F´'s own timer wakes on
  wall-clock time.
- **The binding is a small hand-written pybind11 module**, with no fprime-python dependency, which
  measured slower to build and per case and gave no less glue.
- **Each case flies a fresh copy of the extension**, the way a vehicle is power-cycled. The check
  passed with no state leak and no per-case cost, and needs no reset code in any component. A reset
  handler per stateful component stays the fallback, reopened if a measured campaign's peak RSS per
  worker threatens the host. One process per case pays process start-up and import on every case, and a
  worker already ends only its own run.
- **An F´ assert takes F´'s fatal route and ends only its own run.** F´'s `AssertFatalAdapter` makes it
  a FATAL event, and F´'s fatal handler ends the process. Cases fly in pytest-xdist workers, so the
  crash fails that case and the rest fly on. The alternatives each take F´'s fatal route out of the
  flight build to spare the lab, or give up the FATAL event and fatal handler the flight build carries
  as F´ ships them:
  - An assert that raises in Python, through a lab hook, takes F´'s fatal route out of the flight
    build.
  - `FW_ASSERTIONS_ALWAYS_ABORT` aborts at the assert, without the FATAL event and fatal handler.
  - A fork per flight is a second way to isolate a run, of our own, for console text the work does not
    need.
  - A length check in the pins or the bus emulator is per-port glue at the edge, and the emulator is
    generated from the same struct (ADR 0006 rev 2).
- **The build meets the sim through the lab**, a hardware-in-the-loop rig (ADR 0006 rev 2).
- **The F´ toolchain is pinned once, by the F´ tag.** The lock holds the versions the framework's
  `requirements.txt` declares at that tag, in a local package that declares the five tools (`cmake`,
  `ninja`, `fprime-tools`, `fprime-fpp`, `fprime-gds`). F´ and Eigen are pinned by release tag, with no
  git submodule, and Renovate bumps both tags. The lock reads the versions from GitHub rather than from
  a clone, so every lock update works without one.

Costs this accepts:

- A fresh copy per case has no measurable per-case cost, and each copy's memory stays with its worker
  until the worker ends.
- An F´ assert after boot ends its worker with F´'s FATAL. xdist fails that case as a crashed worker,
  the Monte Carlo plugin records the crash as "worker crashed", and the worker is replaced. Under `-n
  0`, a FATAL ends the session. F´'s own text is not in the failure.
- The deployment has F´'s real rate groups, CommandDispatcher and PrmDb, and differs from a standard
  deployment only in its threadless tasks, its stub raw time, and the lab's stand-ins and pins. The
  rate groups' health telemetry is recorded on F´'s stub raw time, so it repeats from the seed with
  cycle times of 0.
- The toolchain pin needs the network to relock, and a changed F´ tag fails the lock check only when F´
  moved those pins; Renovate relocks on a tag bump.
- Each flight's record names which FSW flew: the build and its identity tell two builds of one commit
  apart, and the F´ build's identity names the commit built from (marked dirty when uncommitted), so a
  stale extension shows against the run file's caller commit. The build is merged in per case without a
  lock, so it can rarely be missing from a flight with a crashed case; any later successful case
  restores it.

## Reopen if

- An F´ FATAL does not end the process.
- Crashes in one session exhaust xdist's restart budget, which is four per worker by default.
- A crashed case's missing cause costs more than finding it.
- A measured campaign's peak RSS per worker threatens the host.
