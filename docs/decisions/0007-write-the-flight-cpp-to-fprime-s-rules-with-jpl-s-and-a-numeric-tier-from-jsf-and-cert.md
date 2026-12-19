# 0007 — Write the flight C++ to F´'s rules, with JPL's and a numeric tier from JSF and CERT

**Status:** accepted
**Decided:** 2026-12-19 (issue 125 Build the F´ flight software to F´'s rules and warnings, with no allocation after the first step)
**Rev:** 1

## Revisions

- **rev 1** — 2026-12-19 — first written (issue 125 Build the F´ flight software to F´'s rules and warnings, with no allocation after the first step).

## Context

The flight software is F´ C++14 with Eigen, run as an extension inside the simulation on a host.
Agents write most of it and one engineer reviews it. It has to be easy to read, easy to maintain,
and fast: no allocation once a step runs, and a step of bounded time. NPR 7150.2D SWE-061 asks a
project to select and adhere to a coding standard, and ECSS-Q-ST-80C 6.3.4 and DO-178C §11.8 ask
the same; none of them names one. Which standard to adopt was settled by a trade of the published
C++ standards against what this code needs.

## Decision

**The flight C++ is written to four sources, and where they disagree the earlier one wins:**

1. **F´'s C++ rules, CPP-1 to CPP-37.**
2. **The JPL Institutional Coding Standard for C (D-60411, levels 1 to 4) and the Power of Ten**,
   where F´'s rules are silent, as F´ adopts JPL's (CPP-27). JPL's levels 1 to 4 carry the Power of
   Ten's ten rules.
3. **From JSF AV C++:** four of its numeric rules and its complexity limit, named in the development
   plan.
4. **From SEI CERT C, which CERT C++ applies to C++:** its two rules on integer division by zero
   and on preventing or detecting maths-function domain and range errors.

Tiers 3 and 4 exist because tiers 1 and 2 have no numeric rule (JPL's numerics are in the MISRA C
levels its public edition leaves out) and no complexity limit: JPL rule 25 bounds a function's
length, not its decisions. The rules, and the build settings and checks that hold them,
are in the [development plan](../development-plan.md).

## Alternatives considered

The options were compared on what this code needs (fit with F´, written for C++, text free to read,
a free tool to check it, coverage of allocation, determinism and numerics, flight heritage) and on
the goals of readable, maintainable and fast (readability provisions, currency, review load,
run-time cost). Numerics were compared as how many of six GNC hazards an option covers: exact
floating-point comparison, a lossy implicit conversion, signed mixed with unsigned, overflow,
integer division by zero, and a domain error in a maths function.

**Two criteria are gates.** An option that does not fit F´, or whose text cannot be read without
buying it, cannot be followed by agents writing F´ code, nor cited by the review that checks them.
"No" fails a gate; "in part" passes it, with the conflict named below. The rows run from the chosen
option, through the options that pass both gates, to those that fail one.

| Option | Fits F´ | Free text | Numeric hazards |
|---|---|---|---|
| **Chosen: F´ + JPL + Power of Ten + the four JSF numeric rules + CERT's two** | yes | yes | 6 of 6 |
| F´ + JPL + Power of Ten + the four JSF rules | yes | yes | 4 of 6 |
| F´ + JPL + Power of Ten + CERT's numeric rules | yes | yes | 5 of 6 |
| F´ + JPL + Power of Ten + AUTOSAR's numeric rules | yes | in part | 6 of 6 |
| F´ + JPL + Power of Ten | yes | yes | 0 |
| F´'s rules alone | yes | yes | 0 |
| SEI CERT C++ | in part | yes | 5 of 6 |
| AUTOSAR C++14 | in part | in part | 6 of 6 |
| F´ + JPL + Power of Ten + MISRA C++:2023's numeric rules | yes | no | 3 of 6 |
| JSF AV C++ in full | no | yes | 4 of 6 |
| MISRA C++:2023 | in part | no | 3 of 6 |
| C++ Core Guidelines | no | yes | 4 of 6 |
| High Integrity C++ 4.0 | no | in part | 3 of 6 |

- **JSF AV C++ in full.** Written for C++03 (AV 8); requires `0` for the null pointer where F´
  requires `nullptr` (AV 175 against CPP-6); bars unsigned arithmetic where F´'s sizes are unsigned
  (AV 163); and allows only certifiable libraries (AV 16), which excludes Eigen. Rejected.
- **MISRA C++:2023.** Its text is sold, licensed to one named reader, so agents cannot work from it
  and the repository cannot cite it. It presumes exceptions, and F´, its autocode and Eigen would be
  adopted code, every violation in which needs a reviewed deviation (MISRA Compliance:2020 §6.4).
  Rejected.
- **AUTOSAR C++14.** Obsolete by its own statement, its work handed to MISRA; its numeric rules that
  matter most here are titles pointing into the sold MISRA C++:2008; and it shares MISRA's
  conflicts with F´. Rejected, and its numeric tier with it.
- **SEI CERT C++.** A security standard: no rule on allocation, determinism or floating-point
  equality, and nothing on readability. Its two rules that close the gaps the JSF tier leaves are
  taken; the rest is not.
- **The C++ Core Guidelines.** They prefer exceptions, lambdas, the STL and the GSL, all of which F´
  forbids, and are an unversioned living document that cannot be cited at a revision. Rejected.
- **High Integrity C++ 4.0.** Its full text sits behind a request form, and it steers state onto the
  heap. Rejected.
- **F´'s rules alone, or with JPL and the Power of Ten.** No numeric rule at all, in code that is
  floating-point arithmetic indexed by integers. Rejected.
- **The four JSF numeric rules alone as the numeric tier.** They miss integer division by zero and
  maths domain errors. Rejected for the two CERT rules added to them.
- **CERT's numeric rules in place of JSF's.** They miss floating-point equality, the hazard most
  particular to GNC code; and CERT INT31-C in place of AV 162 permits the signed and unsigned mix
  that AV 162 makes visible where F´'s sizes meet its indices. Rejected.
- **No complexity limit**, leaving JPL rule 25's function length to do the work. Length does not
  bound a function's decisions, and readability is the first goal. Rejected.
- **NPR 7150.2D SWE-220's complexity limit of 15** in place of AV 3's 20. Written for components
  classed safety-critical, which this software is not. Rejected.

N7 Space's flight C++20 guidelines (ESA ADCSS 2024), the GSFC C++ standard (2003) and ESA
BSSC(2000)1 were found but not scored: their text could not be read.

## Consequences

- Every rule has a free text, so an agent can read the rule it writes to and a review can cite it.
- No layer covers floating-point division by zero or NaN propagation; review holds them.
- The code makes no conformance claim a third party would recognise against MISRA, AUTOSAR or CERT.
- Reopens if: an external conformance claim is needed (a DO-178C level, safety-critical
  classification under NPR 7150.2D, or a customer review under ECSS-Q-ST-80C), which points to
  MISRA C++:2023 bought with its deviations; F´ adopts another standard or a numeric tier of its own;
  F´ moves past C++14; N7 Space's guidelines become readable; or a floating-point division or NaN
  defect reaches review.
