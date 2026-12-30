# Architecture decision records

**Rev:** 2

An ADR records a choice that took a **trade study**: real alternatives, analysed against each other.
A decision that did not need that analysis is a convention, and belongs in the document that governs
its subject, not here. New ADR: copy
[`TEMPLATE.md`](TEMPLATE.md), take the lowest free number, and add it to the table.

**An ADR is versioned, not frozen.** Merged text is revisable, and a correction is a new rev rather
than a block appended to the old text. The rev is in the ADR's head, with one line per rev in its
*Revisions* section; prior text is in git. Nothing bounds when a rev is permitted — that is a
judgement call.

**A rev that changes what was chosen moves the `Decided` date with it**, because that date is when
the choice was taken, not when the work merged. A rev that changes only how the decision is stated
leaves it.

**A citation pins a rev** — `ADR NNNN rev M`, never bare, and a link to an ADR is titled the same
way. Revving an ADR therefore reaches every document citing it, each of which is then updated or
re-decided rather than left to age silently. A *Revisions* line pins the rev it names deliberately,
and is the one exemption. **Write an illustrative example with `NNNN`, never a live number** —
nothing distinguishes an example from a citation, so a real number in one is held to that ADR's
current rev and breaks when it revs.

**Supersession is expressed through revving.** The replacing ADR lands alongside, and the replaced
one takes a rev whose *Revisions* line records `superseded by ADR NNNN rev M` — wholly, with
`Status:` flipped, or in the named part. A decision simply gone is `deprecated`.

**Numbers are contiguous and reusable.** Where documents merge, the freed numbers return to the pool.
A number identifies a document rather than a moment: a squash commit on `main` naming one cannot be
amended, so a number in git history need not mean what it means here.

**An ADR records this repository's decisions.** It does not cite another repository's ADR. Where it
relies on behaviour another repository provides, it states that behaviour in plain prose.

**A decision is stated plainly.** No attribution marking who decided — no `(owner, YYYY-MM-DD)`
marker, no parenthetical naming a person, and no quote of what someone said. The record is the
decision and its reasoning, not who ruled it.

| # | Rev | Decided | Decision |
|---|---|---|---|
| [0001](0001-judge-monte-carlo-sessions-with-requirement-analyzers.md) | 2 | 2026-11-11 | Judge Monte Carlo sessions with requirement analyzers |
| [0002](0002-fly-missions-from-notebooks-against-a-requirements-tree.md) | 2 | 2026-11-17 | Fly missions from notebooks against a requirements tree |
| [0003](0003-fly-the-fprime-flight-software-inside-the-basilisk-process.md) | 4 | 2026-11-22 | Fly the F´ flight software inside the Basilisk process |
| [0004](0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md) | 3 | 2026-11-13 | Hold both builds to one FPP contract, spoken in F´'s names |
| [0005](0005-partition-each-build-into-rio-cdh-gnc-and-platform-one-frame-per-tick.md) | 2 | 2026-11-13 | Partition each build into RIO, CDH, GNC and platform, one frame per tick |
| [0006](0006-meet-the-sim-as-a-hardware-in-the-loop-rig-on-bus-bytes.md) | 1 | 2026-11-14 | Meet the sim as a hardware-in-the-loop rig, on bus bytes |
| [0007](0007-write-the-flight-cpp-to-fprime-s-rules-with-jpl-s-and-a-numeric-tier-from-jsf-and-cert.md) | 2 | 2026-12-19 | Write the flight C++ to F´'s rules, with JPL's and a numeric tier from JSF and CERT |
| [0008](0008-check-the-flight-cpp-against-its-standard-with-codeql-fprime-s-queries-and-the-cert-c-pack.md) | 2 | 2026-12-19 | Check the flight C++ against its standard with CodeQL, F´'s queries and the CERT C pack |

## Revisions

- **rev 2** — 2026-11-11 — an ADR cites no other repository's ADR (issue 29 missions).
- **rev 1** — 2026-10-31 — first written (stand-up).
