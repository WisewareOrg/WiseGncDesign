# 0007 — Write the flight C++ to F´'s rules, and build it with F´'s warnings

**Status:** accepted
**Decided:** 2026-12-19 (issue 125 Build the F´ flight software to F´'s rules and warnings, with no allocation after the first step)
**Rev:** 1

## Revisions

- **rev 1** — 2026-12-19 — first written (issue 125 Build the F´ flight software to F´'s rules and warnings, with no allocation after the first step).

## Context

Agents write most of the flight C++, and one engineer reviews it. A coding standard gives both a rule
to write and review against; the compiler and the tests hold the part of it a tool can check. The
flight software runs in a simulation on a host, with no hardware and no attacker. What it needs is
code that runs right, a frame fast enough to iterate on GNC, and no allocation once a frame runs,
because an allocation costs unbounded time.

## Decision

**The flight C++ is written to three standards, and where they disagree the earlier one wins:** F´'s
C++ rules (CPP-1 to CPP-37); the JPL Institutional Coding Standard for C where F´'s rules are
silent, as F´ itself adopts it (CPP-27); and, from JSF AV C++, the numeric rules neither has
(AV 162, 180, 202, 203).

**The compiler holds what it can, at F´'s own warning level.** F´'s validation set fails the build
on any warning over everything compiled, the C++ written here takes a few more warnings those
standards name, and it builds without exceptions or RTTI.

**No allocation after startup is held by a test**, which flies the deployment and fails on any
allocation by the flight software after its first step.

The rules, the settings and the check holding each are in the
[development plan](../development-plan.md).

## Alternatives considered

- **Every warning gcc offers, at its strictest level, as errors.** The Power of 10 rule 10 and JPL
  rule 2 read that way. `-Wnull-dereference`, `-Wstrict-overflow`, `-Walloc-size-larger-than` and
  `-Wstack-usage` refuse ordinary Eigen matrix arithmetic, in Eigen's code inlined into ours, where
  nothing written here can change it; `-Wpadded`'s answer changes with the compiler's version; and
  most of the rest is style. No user of F´ was found to run them. Rejected; this is where the
  build falls short of JPL rule 2's highest level.
- **F´'s default for a project, no warning set.** Leaves JPL rule 2 unmet with nothing in its place.
  Rejected.
- **A compiler warning for allocation** (`-Walloc-size-larger-than=0`). It sees only an allocation
  whose size the compiler can bound in one file: it misses `new` reached through another file and a
  container's growth, and it refuses Eigen. Rejected.
- **Lock the allocator after startup and trap `malloc`**, as some of F´'s microcontroller ports do.
  It replaces the allocator of a process Python shares, and is a mechanism of this repository's
  own to keep; the test sees the same allocations in the frames it flies. Rejected.
- **A static analyzer for allocation.** None of the free ones separates startup from a frame.
  Rejected for this check.
- **All of JSF AV C++.** It disagrees with F´'s rules line by line: the C++ it targets (AV 8), the
  null pointer (AV 175 against CPP-6), unsigned types (AV 163). Rejected.
- **MISRA C++.** Its text is sold. **AUTOSAR C++14.** Superseded by MISRA C++. Rejected.
- **Run-time hardening** (stack protector, fortified libc, control-flow protection). It defends
  against an attacker this process does not have, and costs time in a frame. Rejected.

## Consequences

- The development plan's rules and settings change without a rev here; a rev here is a change of
  standard, or of how the rules are held.
- A new component meets the settings without listing them, and a warning fails the build.
- An allocation in a path the test does not fly is not seen; review holds the rest.
- Which static analyzer the flight C++ adopts is a separate decision.
