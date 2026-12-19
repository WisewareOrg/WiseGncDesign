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

**The flight C++ is written to three standards, and where they disagree the earlier one wins:**

1. **F´'s C++ rules, CPP-1 to CPP-37**: the framework's own rules for its flight C++. Among them: no
   dynamic memory after initialization (CPP-1), no exceptions, RTTI, STL or `std::string`
   (CPP-25).
2. **The JPL Institutional Coding Standard for C**, where F´'s rules are silent. F´ adopts it where
   applicable (CPP-27), and the Power of 10 is within it.
3. **From JSF AV C++, the numeric rules neither has:** no mixing of signed and unsigned (AV 162), no
   implicit conversion that loses information (AV 180), no exact comparison of floating-point values
   (AV 202), no overflow in an expression (AV 203).

Eigen is used in flight code with fixed-size types only, since its run-time-sized types allocate
(CPP-1).

**The build holds what a compiler can:**

| Setting | Holds |
|---|---|
| F´'s validation set (`-Wall -Wextra -pedantic -Wconversion -Wdouble-promotion -Wshadow -Wold-style-cast`) as errors, over everything compiled | JPL rule 2, no warnings left; AV 180, AV 162 in part |
| `-Wfloat-equal`, `-Wvla`, `-Wduplicated-cond`, `-Wduplicated-branches` and `-Wlogical-op` on the C++ written here, our generators' output included | AV 202; a stack sized at run time, which F´ allows only so its generated ports compile; a condition or branch copied without its edit |
| `-fno-exceptions` and `-fno-rtti` | CPP-25; AV 208 |
| F´'s and Eigen's headers are system headers | The stricter warnings bind the code written here, not code this repository does not edit |

The Python bindings that host the flight software are test equipment: they may throw, use RTTI and
allocate.

**No allocation after startup is held by a test.** It flies the deployment under memray and fails on
any allocation by the flight software after its first step (CPP-1, JPL rule 5, Power of 10 rule 3).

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

- A new component meets the settings without listing them, and a warning fails the build.
- F´'s source and FPP's generated `.cpp` files are held to F´'s set only. FPP's generated headers for this repository's components are not system headers, so every file here that includes them meets the stricter set too.
- An allocation in a path the test does not fly is not seen; review holds the rest.
- Which static analyzer the flight C++ adopts is a separate decision.
