# 0004 — Hold both builds to one FPP contract, spoken in F´'s names

**Status:** accepted
**Decided:** 2026-12-21 (issue 51 two edges design; issue 52 tooling checks; issue 128 Fly F´'s real
telemetry downlink)
**Rev:** 4

## Revisions

- **rev 4** — 2026-12-21 — moves the ADR into the org ADR template's shape and revises the decision: a
  build downlinks each channel's last write of a frame, as F´'s telemetry database does, in place of
  every write, and "in the order written" is frame by frame; the F´ build downlinks through F´'s own
  comm stack, and its station deframes with fprime-gds's deframer; the rejected per-tick drain is
  reversed on the measurement of `spike/telemetry_downlink_main` (issue 128 Fly F´'s real telemetry
  downlink).
- **rev 3** — 2026-11-22 — `parameters` also takes the case's vehicle, `parameters(scenario, vehicle)`,
  since WiseDynamics' scenario no longer builds the vehicle a notebook reads (issue 19 the org Python
  standard).
- **rev 2** — 2026-11-13 — retitled from "Carry commands and telemetry in F´'s form, from one FPP
  dictionary" and rewritten to two edges: RadioEdge in F´'s names, the F´ ground station, typing
  after the run, FPP as the contract read through the native `fpp to-json`, generated named tuples,
  parameter files, and parity as an analyzer; with the checks that support them (issue 52 tooling
  checks); rates as FPP constants (issue 57 GNC sub-topology); the rejected configuration on an F´
  port, the rejected FSW telemetry in Basilisk message structs and the boot(prm_path) check, moved
  from ADR 0003 rev 3; role groups and named-tuple defaults stated as consequences, and mechanics
  their tickets record left to them (issue 85 one decision per ADR); the extension named
  `_wise_fsw_<configuration>` (issue 64 The F´ build on WiseDynamics' host module, one extension
  per configuration); parity compares GNC telemetry and the GNC command log, and a build's
  parameter values are checked by its own boot tests (issue 66 Parity is an analyzer over run
  files).
- **rev 1** — 2026-11-13 — first written (issue 37 the dictionary; issue 38 commands into the F´
  build).

## Question

One ground commands either build, records the telemetry either build writes, and the same analyzers
judge both. How do the two builds meet that ground, and what does each downlink?

The need behind it:

- An algorithm flies in Python before any F´ build of it exists, with no compiler.
- F´ is good flight software in its own right, so flying the F´ build with F´'s real ground data
  system must stay possible.

The constraints: the F´ build runs inside Basilisk with nothing on a thread of its own (ADR 0003
rev 5), and each build has its own CDH (ADR 0005 rev 2).

The criteria, fixed before any option was judged:

1. One ground, one vocabulary and one set of analyzers serve both builds.
2. The Python build carries no F´ codec and needs no compiler or F´ build.
3. The F´ build's ground interface is F´'s own, so a real ground data system could replace the
   ground's station.
4. The sim does not set the telemetry rate or lose writes.
5. What the F´ build downlinks is what a real F´ deployment downlinks, and the Python build's record
   matches it.
6. No allocation after the first step, and no per-frame cost that shows in a campaign.

## Options

The contract's source, and how each build meets it:

- The Python build speaking F´ packets.
- Names at the ground, and a station for the F´ build that turns names into F´ packets and F´'s
  frames into values.
- Commands and telemetry declared in Python, with FPP generated at port time.
- A Python build that reads the F´ build's dictionary.

How FPP is read, and what is generated from it:

- The native `fpp to-json`, F´'s wrapper around it, or `fpp to-layout`.
- Dictionaries, or generated named tuples, for an algorithm's inputs, outputs, telemetry and
  parameters.

Parameters:

- A Python writer and reader for F´'s binary parameter format.
- JSON per case, with F´'s `fprime-prm-write` making the file stock PrmDb loads.
- The Python build taking each algorithm's parameters function directly, with a file only for F´.
- An algorithm's configuration on an F´ port, sent at boot by the sim glue.

What is compared:

- Parity over every command and every channel.
- Parity over the GNC telemetry and the GNC command log, as a minimum.

Commands to the F´ build:

- A hand-written passive dispatcher.
- The stock dispatcher drained from outside.
- The stock dispatcher on a task with no thread, run on the tick.

How telemetry leaves a build:

- Every write logged by a stand-in that taps each write.
- F´'s own downlink: `CdhCore`'s telemetry database through `ComFprime`'s comm stack.
- Telemetry sampled on the simulation's recording grid.
- Flight software telemetry in Basilisk message structs.
- A vector or quaternion as one array-typed channel, or one scalar channel per component.

What the Python build keeps, if the F´ build downlinks F´'s way:

- Every write.
- Each channel's last write of a frame.

How the ground reads the F´ build's frames:

- fprime-gds's deframer over a memoryview.
- A deframer reimplemented in the station.
- Frames fed one at a time from sizes the flight records.

## Method

- **Prototype and testing**, on branch `spike/two_edges` (2026-11-13): the native `fpp to-json`,
  `fprime-prm-write` with stock PrmDb, and a parameter path set at boot, each run on a scratch model or
  deployment.
- **Prototype and testing**, on branch `spike/telemetry_downlink_main` (2026-12-21): F´'s downlink flown
  against main in both parity configurations, compared with main's run files dataset by dataset, with
  the allocation check, determinism runs, and timings of a hot loop and a session.
- **Survey** of the run files of a full-count flight, for a channel written twice in one frame
  (2026-12-21).
- **Engineering judgement** for the options no run measured: each is argued against the criteria
  from what F´ and the Python build are.

## Evidence

At `6f6276e` (2026-11-13), the Python build imitated F´'s wire format: it decoded F´ command packets,
imitated F´'s responses and packed telemetry into F´'s types. That is a Python version of F´ written
as glue, which fails criteria 1 and 2 together. Flying the F´ build with F´'s real ground data system
had to stay possible, so names and values never move inside the F´ build's extension, the generated
dictionary JSON stays, and telemetry leaves through F´'s telemetry ports.

At `7bc1f7a` (2026-12-21), the F´ build had no comm stack: a stand-in for it packed every write into
telemetry packets. F´'s downlink, `CdhCore`'s telemetry database through `ComFprime`, keeps one value
per channel per frame and sends it on a comm rate group after the GNC.

### The checks

The first three ran on branch `spike/two_edges` against main `6f6276e`, F´ v4.4.2, fpp 3.4.0
([`8c83a2a`](https://github.com/WisewareOrg/WiseGncDesign/tree/8c83a2a63adf362fa01a41ac42d8d4f3edeebfdb/spikes/fpp),
[`9eccec3`](https://github.com/WisewareOrg/WiseGncDesign/tree/9eccec3186d03163ea49a8e99ce1dacdf798a8e8/spikes/fprime),
2026-11-13).

**Native `fpp to-json`: PASS** (`8c83a2a`, `spikes/fpp/`). The native binary, with no Java, gives
the instances, connections with port numbers, constants and `@` annotations, through a topology that
imports a GNC sub-topology. `fprime_fpp/fpp to-json -d out fpp/Gnc.fpp fpp/Top.fpp`, exit 0, 0.01 s
on the scratch model; `python3 -I reader.py out`, condensed:

```
instances:   Gnc.nav:Nav  Gnc.ctrl:Ctrl  Gnc.log:Log  Gnc.rg:RateGroup  Top.drv:Driver
constants:   navDivider 1  ctrlDivider 10  tickHz 100  gain 2.5  name "gnc"
Top.Deploy:  Gnc.rg.RateGroupMemberOut[0] -> Gnc.nav.schedIn[0]   (and [1] ctrl, [2] log)
annotations: "provides: SRS010 free text, with spaces", "post-annotation on instance nav"
```

A missing imported group, an unresolved port number or a lost annotation would have shown in
`Top.Deploy`'s connections or the annotation list. Not covered: real F´ components (the components
were scratch ones), auto-numbered port arrays, and types, struct member order and parameter entries.

**`fprime-prm-write` and stock PrmDb: PASS** (`9eccec3`, `spikes/fprime/`). F´'s tool turns a case's
JSON into the `.dat` stock PrmDb loads at boot. `fprime-prm-write dat prm/nav_case.json -d
SpikeTopologyDictionary.json`, then `python spike_check.py b prm/nav_case.dat`. The JSON form it
takes is `{"<deployment>.<instance>": {"<param>": value}}`:

```
PrmFileLoadComplete : Parameter file load completed. Database: ACTIVE, Records: 2 (2 added and 0 updated).
nav.mu 398600441800000.0 valid
nav.dcm_PB [[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]] valid
```

With the file missing, PrmDb reports `PrmFileReadError` and both parameters stay invalid, so a load
that failed would have shown. Not covered: this deployment's dictionary; the check used a scratch
deployment's.

**boot(prm_path): PASS** (`9eccec3`, `spikes/fprime/`). Setup moves out of import into
`boot(prm_path)`, and PrmDb reads the case's file there. `python spike_check.py b <case>.dat` from
two processes with two files: each read its own case's `mu`, so a path that never reached PrmDb
would have shown as equal values.

**F´'s downlink on current main: PASS**
([`31b03a1`](https://github.com/WisewareOrg/WiseGncDesign/tree/31b03a1a6055948c72ec1f51df377250a4634c4b/spike),
branch `spike/telemetry_downlink_main`, 2026-12-21, against main `7bc1f7a`, F´ v4.4.2, fprime-gds
4.4.0). 60 run files (10 cases × 6 parity flights, `--full-monte-carlo`), compared dataset by dataset
with main's, plus the allocation check, determinism runs and timings:

- **Datasets:** 1040 identical; 80 differ, all `nav.navState` losing `initialized` at the NavInit tick
  on both builds; 0 missing; 0 differences left unexplained by last-write-per-tag. A lost write would
  have shown as one.
- **Allocation:** the allocation check passed 12/12. Allocations at boot, in the first step and in the
  later steps were 18, 0 and 0.
- **Determinism:** a case flown alone, after another, and in two launches was bit-identical, with the
  same key order.
- **Wall clock:** a 12-case session took 7.48 s on main and 8.76 s with F´'s downlink (17% more). A
  profile put most of the difference in the ground deframing one large drain over `bytes`, which
  copies the rest of the buffer per frame. fprime-gds's `deframe_all` over a memoryview took 6.4 ms
  for 5,700 frames, where `bytes` took 92 ms. The deframer fed per frame was measured as a bench
  only: 2.8 µs a frame.
- **Not covered:** `CdhCore` (the spike declared the telemetry database itself); frames of more than
  one packet outside a lab test of one configuration.

**One channel is written twice in a frame** (2026-12-21, main `0a45d56`). A scan of 2,300 run files
of a full-count flight, both builds, found `nav.navState` written twice at the NavInit tick in every
ImuDeadReckoning file, on both builds. `spinner.wheelTorque` and `nav.bodyEci*`, the channels the
requirements' analyses read, were written once per frame in every file, so the verification
justification of SRS006 holds.

## Decision

### The radio edge speaks F´'s vocabulary, and only the F´ build sees packets

- **The ground speaks names and values:** `<instance>.<entry>` names, values in FPP types, and
  `Fw.CmdResponse` codes, on both builds.
- **The F´ ground station in the ground segment does the GDS's job:** names to F´ command packets, and
  F´'s telemetry frames to values, unframed by fprime-gds's own deframer. Real F´ packets and frames
  exist only between it and the F´ build's per-configuration extension.
- **The Python build takes names directly**, and its CDH dispatches by name.
- **The F´ build dispatches through F´'s stock `Svc.CmdDispatcher`, unmodified,** on a task with no
  thread, run on the tick.

### Telemetry is pushed, and typed after the run

- **Every downlinked write is logged with the flight software's time tag, in the order written:**
  frame by frame, each channel's writes in the order of its frames. Order across channels within one
  frame is not kept. Nothing on the sim side samples or decimates it.
- **Each build downlinks a channel's last write of each frame**, as F´'s telemetry database does. The F´
  build does it through `CdhCore`'s `TlmChan`, the Python build in its decode. A frame is one tick (ADR
  0005 rev 2).
- **The recorder keeps raw writes during the run** and types them with the dictionary after it.
- **A vector or quaternion is one channel of an array type**, written in one write.

### FPP is the contract

- **Both builds fly one FPP model:** types, role groups, commands, telemetry, parameters, capability
  claims, and each configuration's GNC sub-topology with its wiring and rates.
- **A rate is an FPP constant in the GNC sub-topology**, not F´'s C++ configuration alone, which
  the Python build cannot read.
- **A role is an instance name**, so an entry reads `<role>.<entry>` in every build.
- **F´'s generated JSON dictionary is the model's published form, and what the ground consumes.** A
  Python build's dictionary is generated from FPP alone with `fpp-to-dict`.
- **Python reads FPP's model through the native `fpp to-json`, in one module**, called directly,
  since F´'s wrapper sends `to-json` to Java. A contract test on the real flight software's FPP holds
  its shape and runs without an F´ build.
- **Each build's CDH is generated from FPP** through that module, with no compiler and no F´ build.
- **FPP types are generated named tuples in Python:** one per struct, and per algorithm its outputs,
  telemetry and parameters.

### Parameters: JSON per case, F´'s tool makes the `.dat`

- **The case's parameter record is JSON**, written by the ground from each algorithm's parameters
  function, which takes the scenario and the case's vehicle. The Python build reads it.
- **F´'s `fprime-prm-write` makes the `.dat` from it**, which stock PrmDb loads at boot. None of
  this repository's code parses or writes F´'s binary parameter format.
- **A load that leaves any parameter invalid fails the case.**

### Parity is an analyzer whose spec is a minimum

- **Parity is an analyzer over run files**, with a stated reason for each tolerance.
- **It compares GNC telemetry and the GNC command log: every command sent to a GNC component.**
  The parameter values a build holds are checked by its own boot tests. A build may add anything
  beyond that, and extras are never compared.

### Why these over the others

- **Names at the ground and a station for the F´ build** keep F´'s codec out of the Python build,
  where the other option made a Python version of F´ (criteria 1 and 2).
- **The native `fpp to-json`** passed its check with no Java; F´'s wrapper needs Java 25. `fpp
  to-layout` stays the fallback if the JSON shape churns: its instance names are unqualified and it
  carries no types, constants or annotations, so it could replace only the connections.
- **Named tuples over dictionaries**, since a misspelled key in a dictionary passes silently.
- **JSON plus `fprime-prm-write`** keeps one case record for both builds, and keeps F´'s codec for
  its binary format out of this repository. The other parameter options each fail one of those, or
  put configuration on an F´ port outside the FPP contract, where parity cannot see it.
- **Parity as a minimum**, since F´ generates commands the Python build lacks and gives no refusal
  reason, so logs over every command and channel would never match.
- **The stock dispatcher on a task with no thread** is the one option that is both F´'s own and
  possible: a hand-written passive dispatcher reimplements F´'s responses and drifts, and the stock
  one drained from outside is impossible, since `CommandDispatcherImpl` is `final` and its dispatch
  protected.
- **FPP as the source of both.** Declaring commands and telemetry in Python moves the contract's
  source at port time, and a Python build reading the F´ build's dictionary needs a compiler before an
  algorithm flies in Python.
- **One array-typed channel for a vector**, since a quaternion over four scalar channels is not one
  write.
- **Telemetry kept out of Basilisk message structs**, since they limit the flight software to fields
  Basilisk defines.
- **F´'s own downlink over a stand-in that taps each write.** The stand-in records writes no F´
  deployment downlinks, and stands in for parts F´ ships. F´'s downlink gave the same datasets on
  both builds but the one same-frame overwrite, no allocation after the first step, and 17% more
  session wall clock, most of it the deframe that fprime-gds's `deframe_all` over a memoryview
  removes.
- **Telemetry sampled on the simulation's recording grid** lets the sim set the rate and lose writes.
  The per-tick packed drain of rev 3 measured no gain over it, and F´'s downlink replaces it.
- **The Python build keeping the last write per frame**, since keeping every write fails parity on
  every same-frame overwrite.
- **fprime-gds's `deframe_all` over a memoryview**, linear, 6.4 ms for 5,700 frames. A deframer
  reimplemented in the station duplicates F´'s GDS, and one fed frame by frame from sizes the flight
  records needs a frame-size queue in the radio driver that no real driver keeps.

### Costs this accepts

- A channel written twice in one frame downlinks only its last write, on both builds. At `7bc1f7a`
  only `nav.navState` is: its `initialized` at the NavInit tick is not downlinked.
- The F´ run file also holds `CdhCore`'s and the comm stack's channels, which parity never compares.
  The F´ station decodes F´ strings for `CdhCore`'s version channels.
- The Python build holds no F´ codec. The F´ ground station is the only Python code that knows F´'s
  packets and, through fprime-gds, its frames, and it is the part a real GDS replaces.
- A ported algorithm's F´ test asserts that its Python build's dictionary entries equal the F´
  build's, IDs aside, so a stale F´ build fails it.
- `to-json`'s layout is unversioned compiler internals, so an `fprime-fpp` bump that moves it fails
  the contract test on its Renovate PR and never mis-wires the Python build.
- Adding a channel or command while prototyping is two edits: the `.fpp` line and the Python that
  writes or handles it. Generating a Python build's dictionary takes 0.1–0.3 s, once per process for
  each model.
- A role's entries are `.fppi` groups a component includes, since `fpp-check` rejects `telemetry` in
  an FPP `interface`.
- Telemetry and outputs default to not written, and a parameter has no default unless its FPP
  declaration gives one, so a missing parameter fails both builds alike.

## Reopen if

- An F´ release drops the cooperative task routine.
- A component needs to block.
- A consumer needs one vector component written apart.
- The per-write log shows in a per-case profile.
- A channel a requirement's analysis reads comes to be written twice in one frame.
