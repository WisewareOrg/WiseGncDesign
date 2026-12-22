# 0006 — Meet the sim as a hardware-in-the-loop rig, on bus bytes

**Status:** accepted
**Decided:** 2026-12-21 (issue 51 two edges design; issue 52 tooling checks; issue 128 Fly F´'s real
telemetry downlink)
**Rev:** 2

## Revisions

- **rev 2** — 2026-12-21 — moves the ADR into the org ADR template's shape and revises the decision:
  the deployment imports F´'s `CdhCore` and `ComFprime` subtopologies whole, at their stock sizes, a
  queue that reaches its depth failing the flight; a stand-in stands in for the radio driver on the
  downlink, in place of the whole comm stack (issue 128 Fly F´'s real telemetry downlink).
- **rev 1** — 2026-11-14 — first written, moved out of ADR 0003 rev 3 (issue 85 one decision
  per ADR); the bus driver, named SimHub at `9eccec3`, is LabBusDriver, named for its job, and
  F´'s Svc.GenericHub is a rejected alternative, from the spike in the decision comment of
  2026-11-16 on issue 63 The lab's bus driver carries bus data into the F´ build; the extension
  named `_wise_fsw_<configuration>` (issue 64 The F´ build on WiseDynamics' host module, one
  extension per configuration); the actuator direction, bytes back out through LabBusDriver and
  the emulator, and the role wiring generated (issue 95 Generate the actuator direction and each
  configuration's role wiring, in both builds).

## Question

How does the F´ build meet the sim, and which of F´'s own parts does the build fly in place of
stand-ins?

The F´ build flies inside Basilisk's process (ADR 0003 rev 5). The lab is the test rig between that
build and the sim: the bus structs, the bus emulator, the stand-ins inside the F´ build's extension
and the pins that move bytes in and out of it. The sim this repository plugs into, WiseDynamics' FSW
host, gives a build Basilisk messages by role and takes actuator commands back by role. Real flight
software meets its hardware through a bus driver that takes bytes. F´ ships `CdhCore` (command
dispatch, events, health, version, the text logger, the fatal path, and the telemetry database) and
`ComFprime` (the comm queue, the framer and a driver-facing stub) as subtopologies, with their sizes
in configuration modules.

The criteria, fixed before any option was judged:

1. If a real F´ deployment would have a part, the F´ build has it, so what the lab flies is what F´
   builds; anything a real deployment would not have is the ground segment (ADR 0004 rev 4) or the
   lab's own.
2. No part of the lab, and no sim glue, names an algorithm, so an added algorithm, sensor or actuator
   adds no C++ to the lab.
3. A departure from F´'s stock parts is a cost to hold and document, so it needs a measured reason.
4. Downlinked telemetry is never silently lost, and a lab check sees a queue that fills.
5. No allocation after the first step.

## Options

The bus:

- Typed ports in place of a bus driver.
- Per-algorithm sim glue.
- F´'s `Svc.GenericHub` in place of a bus driver.
- A bus driver on F´ `serial` ports, taking bytes.

The comm stack on the downlink:

- A stand-in for the whole comm stack.
- F´'s components declared one by one, copying the subtopologies' wiring.
- F´'s `CdhCore` and `ComFprime` imported whole, at F´'s stock sizes, with a stand-in for the radio
  driver.
- `CdhCore` imported with its parts that fight the lab disconnected: the text logger's console output,
  and F´'s fatal path in favour of an assert that raises in Python.
- Queue and bucket sizes generated from each deployment's dictionary, a full queue impossible by
  construction.

How a full queue is caught:

- Build parity as the guard against downlink loss.
- An `Os::Queue` that asserts on a full send, in place of F´'s.
- A check in the lab's scheduler of every queue's high-water mark after each pump.

## Method

- **Prototype and testing** on branch `spike/two_edges` (2026-11-13), for the bus driver, against main
  `6f6276e`, F´ v4.4.2, fpp 3.4.0, pybind11 3.1.0.
- **Source reading** of F´'s `Svc.GenericHub` (2026-11-16).
- **Prototype and testing** on branch `spike/telemetry_downlink_main` (2026-12-21), for the comm stack:
  F´'s `ComFprime` imported whole and flown in both parity configurations, with the allocation check
  and timings, and the same chain with a different bucket count.
- **Engineering judgement** for the options no run measured, argued against the criteria.

## Evidence

At `6f6276e` (2026-11-13), the F´ build's glue to the sim was wired by hand for one algorithm, so every
added algorithm or sensor needed C++ in the bridge and the pins.

**A bus driver on F´ serial ports: PASS**
([`9eccec3`](https://github.com/WisewareOrg/WiseGncDesign/tree/9eccec3186d03163ea49a8e99ce1dacdf798a8e8/spikes/fprime),
2026-11-13). Bytes Python's `struct.pack` writes for a bus struct equal F´'s serialization, and the
bus driver delivers them as the typed struct. `python spike_check.py a`:

```
python struct.pack: 0000001cbe991a083f847ae147ae147bbf947ae1…40239d013a92a305
F´ serializeTo    : 0000001cbe991a083f847ae147ae147bbf947ae1…40239d013a92a305
push status 0 -> imuSink got 1 123456789000 [0.01, -0.02, 0.03] [1.5, -2.25, 9.80665]
little-endian push decodes as 583948143490498560 [7.688e+284, …]
```

The little-endian push is the failure the comparison would have shown.

**`Svc.GenericHub`** (source reading, 2026-11-16, the decision comment on issue 63 The lab's bus
driver carries bus data into the F´ build). FPP 3.4.0 writes serial-to-typed port calls with
unqualified serializer names, so a hub outside the bus module does not compile. It also needs a
buffer manager, an allocator and its own hub-to-hub framing, and its source shows it would pass a long
push silently and drop a wrong port silently.

**No reason was recorded for hand-declaring F´'s components** rather than importing its
subtopologies: the deployment grew ticket by ticket.

**F´'s `ComFprime` imported whole: PASS**
([`210459e`](https://github.com/WisewareOrg/WiseGncDesign/commit/210459e7d8477e1e55ef371911a2e8b170182ab6),
reverted at
[`2c77e74`](https://github.com/WisewareOrg/WiseGncDesign/commit/2c77e748175bee0c608cc6fbe6e8886e3994b618),
on `spike/telemetry_downlink_main`, 2026-12-21). It flew both parity configurations with
`ComFprime`'s sizes, uplink half idle. The allocation check passed 12/12, boot allocations were 19, and
the post-tick pump took 3.5–3.7 µs a frame. Not covered: `CdhCore`.

**Stock sizes on that chain**
([`31b03a1`](https://github.com/WisewareOrg/WiseGncDesign/tree/31b03a1a6055948c72ec1f51df377250a4634c4b/spike),
2026-12-21):

- 500 telemetry-database buckets against about 50 channels; 500 buckets cost 0.7 µs a frame more than
  32.
- A 500-deep telemetry queue against 1–2 packets a frame.
- A 50-message queue against a high-water mark of 1.
- With the ready signal withheld, a WheelSpinning flight downlinked nothing and still passed parity and
  the allocation check.

## Decision

- **If a real F´ deployment would have it, it is inside the F´ build's extension.** Each stand-in
  replaces one real thing: the bus driver, the radio driver, the clock, its time source and its timer.
  Anything a real deployment would not have is ground segment (ADR 0004 rev 4) or the lab's own; the
  lab's pins are compiled in as a test connector.
- **Bus structs in FPP mirror Basilisk messages**, each held to the real message by a test.
- **A bus emulator, generated from the bus structs, turns Basilisk messages into their bytes**, and
  an actuator's bytes back into its Basilisk message.
- **The bus driver takes the bytes on F´ `serial` ports** and delivers typed bus structs, and takes
  typed bus structs back as bytes on `serial` ports.
- **No part of the lab, and no sim glue, names an algorithm.**
- **What F´ ships as a subtopology is taken whole, at F´'s sizes, and a queue that reaches its depth
  fails the flight in the lab:**
  - `CdhCore`: command dispatch, events, health, version, the text logger, the fatal path, and
    `TlmChan` as the telemetry database;
  - `ComFprime`: the comm queue, the framer, the driver-facing stub, and its uplink half, idle.

  F´'s own rate-group driver splits each tick: the GNC first, then a comm rate group running the
  schedule the subtopologies expose. The stock sizes are safe to take because the lab's cooperative
  scheduler checks every queue's high-water mark after each pump, so F´'s drop-on-full paths are
  failures in the lab, not lost messages.
- **The radio driver stand-in takes F´'s framed bytes on a ByteStream driver's ports**, synchronously
  within the step, and signals ready itself when it starts, as a radio driver does when its link comes
  up.

Why these over the others:

- **Bytes on `serial` ports** over typed ports, which stay the fallback: the bus-driver check passed,
  and a real bus driver takes bytes. Per-algorithm glue needs C++ for every added algorithm or sensor,
  and `Svc.GenericHub` does not compile outside the bus module and passes errors silently.
- **The import** over declaring F´'s components one by one, which copies F´'s wiring and drifts from it
  at each F´ release.
- **Stock sizes and the full-queue check** over sizes generated from each deployment's dictionary,
  which is a generator of our own against compile-time F´ configuration that every configuration shares
  and buys nothing measured. Build parity as the guard sees only channels both builds write, and
  passed a flight with no telemetry. A check in the scheduler catches the same fills as an `Os::Queue`
  that asserts on a full send, which changes every drop port F´-wide, in about 40 lines and CMake.
- **`CdhCore` taken whole** over taking it with its parts that fight the lab disconnected: each is a
  departure from stock to hold and document, and the lab flies the software as F´ builds it.

Costs this accepts:

- An added sensor or actuator is FPP declarations; its wiring is generated, and no sim glue is written
  for it. The bus structs are a hand-kept mirror of Basilisk's messages; a test fails when one drifts.
- The F´ run file and dictionary also hold `CdhCore`'s and the comm stack's commands, events and
  channels.
- The telemetry database's bucket pool and the framer's buffers have stock margins, and F´ reports
  their exhaustion only by events: no lab check sees them.

## Reopen if

- A flight reaches a queue's depth under stock sizes.
- A deployment nears 500 channels.
- F´ changes what `CdhCore` or `ComFprime` hold.
