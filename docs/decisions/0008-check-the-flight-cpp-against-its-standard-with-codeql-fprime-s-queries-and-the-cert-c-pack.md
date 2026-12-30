# 0008 — Check the flight C++ against its standard with CodeQL, F´'s queries and the CERT C pack

**Status:** accepted
**Decided:** 2026-12-19 (issue 222 Check the flight C++ against its code standard with a static analyzer)
**Rev:** 2

## Revisions

- **rev 2** — 2026-12-26 — the JSF AV 180 query's rejection rests on the compiler's conversion
  warnings ADR 0007 rev 2 C4 names, since in C++ `-Wconversion` alone leaves a change of sign out; and
  wise-ci's C and C++ CodeQL leg is a second run over the flight C++ with its own queries, among them
  ones this ADR rejected, so this ADR's choice governs the `code-standard` job's run (issue 255
  WiseGncDesign runs every check through the one wise-ci entry).
- **rev 1** — 2026-12-19 — first written (issue 222 Check the flight C++ against its code standard with a static analyzer).

## Context

[ADR 0007 rev 2](0007-write-the-flight-cpp-to-fprime-s-rules-with-jpl-s-and-a-numeric-tier-from-jsf-and-cert.md)
chose the standards the flight C++ is written to, and the development plan held several of their rules
by review alone: AV 3 (cyclomatic complexity), INT33-C (division by zero) and FLP32-C (maths-function
domain and pole errors), with an allocation on a path no test flies. One reviewer cannot hold those by
eye on every change. Published practice asks that conformance to the coding standard be checked by a
tool where one can: NPR 7150.2D SWE-135 (static analysis) and SWE-185 (secure coding standard
verification), ECSS-Q-ST-80C 6.3.4.3, DO-178C Table A-5 (source conforms to standards). A check that
replaces review is trusted without review, so what it holds, how far, and what it leaves to review
have to be stated (DO-330's lens). Which analyzer to adopt, and for which rules, was settled by a
trade of the free analyzers against what this code needs.

## Decision

**The flight C++ is checked by CodeQL, with no second analyzer.** It holds, as far as the development
plan's *Rules CodeQL holds* table says for each:

- **AV 3**, by CodeQL's own JSF AV 3 query.
- **AV 162**, by its JSF AV 162 query.
- **AV 203 for signed integers**, by the CERT C pack's signed-integer-overflow query (INT32-C).
- **INT33-C**, by F´'s division-guard query, not the CERT pack's: F´'s accepts a divisor guarded by
  `FW_ASSERT`, the CERT query flags it, and ADR 0007 rev 2 ranks F´'s rules first.
- **FLP32-C**, by the CERT pack's unchecked-range-domain-pole-errors query, as far as it reaches. No
  custom query is written.
- **JPL C levels 1 to 4 and F´'s own checks**, by CodeQL's `JPL_C` queries and all of F´'s own queries,
  with F´'s refinements in place of the stock queries they refine.

Every other rule of ADR 0007 rev 2 stays with review, as the review-held table below lists. The
per-query list is the development plan's *Rules CodeQL holds* table, which this ADR cites and does not
repeat. Each query in the suite is held as written, so a finding, a false positive included, is
cleared by changing the code; a false positive costs a rewrite (K2). The suppression mechanism is not
run, so no suppression comment can take effect.

## Alternatives considered

"Today's" flight C++ is the tree at commit ab11eff. Evidence marks, as ADR 0007 rev 2 uses them,
with one added: **M**, measured in a scratch run; **R**,
the source's own text was read; **S**, read through a summary; **I**, inferred. K1 and K2 were
measured on small probe functions written for the study and not kept in the repository. Confinement
to the flight C++ is not a criterion: every candidate's output can be filtered by file.

### Criteria

| # | Criterion | Source |
|---|---|---|
| K1 | Detects a violation of the rule | DO-178C Table A-5; DO-330 |
| K2 | Quiet on valid variants of the same rule | precision: a false positive costs a rewrite |
| K3 | Quiet, or few findings, on today's flight C++ | cost of adoption: every finding is fixed |
| K4 | Can fail CI, through an exit code or an output that can be checked | the need: CI fails on a broken rule |
| K5 | Free for this repository | ADR 0007 rev 2 C4 |
| K6 | Pinned exactly and bumped by Renovate | the plan's *Development environment*: one toolchain, Renovate-managed |
| K7 | Things added (tools, configs, builds) | standing preference: fewer things |
| K8 | Used on flight code elsewhere | ADR 0007 rev 2 C4 evidence |

### Which analyzer holds AV 3, INT33-C and FLP32-C

Options, against the probes this study ran: a function of cyclomatic complexity 23 to 25, one 24-case
`switch`, `/` and `%` with an unknown divisor, `acos`, `asin`, `sqrt` and `log` of an unknown argument,
and valid variants of each. K1 to K3 are scored in the rule columns, K4 to K8 in the others.

| Tool | AV 3 | INT33-C | FLP32-C | K4 fails CI | K5 free | K6 pin | K7 things added | K8 flight use | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| **CodeQL** (JSF AV 3 query; F´'s division-guard query; CERT C pack's div-or-rem-by-zero and unchecked-range-domain-pole-errors queries) | detects; counts each `case` (flags the 24-case switch); 0 on real code | both queries detect `/` and `%`, quiet on an `if` guard; 0 on real code | detects `acos`/`asin` of an unknown argument and any call on a provably out-of-domain constant (`sqrt(-1.0)`, `log(0.0)`); misses `sqrt`/`log`/`pow` of an unknown argument; false positive on a valid `\|\|` early-return guard and on an `fmin`/`fmax` clamp; quiet on an `&&` guard | exits 0 always; its SARIF output can be checked | yes, while the repository is public and OSI-licensed (*Licence*) | yes: the CLI with the standard queries, and each pack by version | one tool for all three rules and the JPL and F´ queries | F´'s CI since 2022, cFS's since 2021 (R, research) | M; R (the pack's `FloatingPoint.qll`, near line 397: `ub(arg) < 0.0`) |
| lizard 1.26.2 | `-C 20` detects; flags the switch too; `-m` does not exempt it | n/a | n/a | exit code | yes | PyPI | a second tool, for AV 3 only | none found (not researched) | M |
| clang-tidy 23.1.7 | no CCN check; `readability-function-cognitive-complexity` is a different metric (exempts the switch) | `clang-analyzer-core.DivideZero` only a known-zero divisor | none | `--warnings-as-errors` | yes | PyPI | a tool needing gcc's headers passed by hand (M) | F´'s `release.clang-tidy` since 2021 (R, research) | M |
| Cppcheck 2.22.0 | none | `zerodiv`/`zerodivcond` only a known zero | `invalidFunctionArg` only a constant argument | `--error-exitcode` | yes | PyPI | a second tool | cFS since 2021, F´ since 2022 (R, research) | M |
| gcc 15.3 `-fanalyzer` | none | silent | silent | `-Werror` | yes | already pinned | a flag | none found | M; crashes on an Eigen unit (R, research) |
| IKOS 3.5 | none | detects (research) | ignores floating point | exits 0 even on "definitely unsafe" | yes (NOSA 1.3) | Docker / LLVM 14 build | a separate LLVM 14 build | BioSentinel (R, research: NTRS 20190032510) | M (research) |
| Cobra 5.3 | flags a long branched function | none | none | exits 0 on every run | yes | source build | a source build | JPL origin; Space ROS (R, research) | M (research) |
| Infer 1.3.0 | none | none | none | not run | yes | not examined | not examined | none found | struck by the research for this need; not run here |

**Chosen: CodeQL alone.** AV 3 by CodeQL's JSF AV 3 query (JSF's own numbering). INT33-C by F´'s
division-guard query, not by the CERT pack's: both detect an unknown divisor and pass an `if` guard
(M), but the CERT query flags a divisor guarded by `FW_ASSERT(b != 0)` and F´'s accepts it (M), and
ADR 0007 rev 2 ranks F´'s rules first, so the CERT query would push the code off F´'s own idiom to
satisfy a duplicate. FLP32-C by the CERT pack's query (CERT C 2016, the plan's edition; R: pack
metadata), as far as the stock query reaches. Whether each query detects its rule rests on its
authors' tests: GitHub's for `cpp-queries` and the coding-standards packs, F´'s `fprime-queries-tests`
for its own (R: present in the F´ clone).

**Rejected.**

- **lizard** holds AV 3 exactly as CodeQL does (both count each `case`, M) but adds a second tool and
  a second pin surface for no rule CodeQL misses.
- **clang-tidy** measures cognitive, not cyclomatic, complexity, so it would hold a rule the plan does
  not state; its INT33-C and FLP32-C reach is a known zero.
- **Cppcheck** reaches constants only.
- **`-fanalyzer`** is silent on both numeric rules and crashes on Eigen.
- **IKOS** ignores floating point, has no exit code.
- **Cobra** has no exit code.
- **Two tools in parallel** (NESC's advice to use more than one engine, S): the second engine adds no
  detection measured here for these rules.

### Which other plan rules the same run takes from review

The same run holds JPL C levels 1 to 4 and F´'s own checks (R: F´ v4.4.2
`.github/actions/codeql/jpl-standard-pack-*.yml`). The plan's other rules, against stock queries on
the same database (M):

| Rule | Stock query | Probe | Today's flight C++ | Decision |
|---|---|---|---|---|
| AV 162 (no signed/unsigned mix) | JSF AV 162 | detects `int + unsigned`, `int < unsigned`; quiet on unsigned + unsigned | 0 | **adopted** |
| AV 203 (no overflow), signed integers | CERT C signed-integer-overflow (INT32-C) | detects unchecked `a + b`, `a * b`; quiet on a pre-checked add | 0 | **adopted** |
| AV 203, unsigned wrap | CERT C unsigned-integer-operations-wrap-around (INT30-C) | detects | 6, each a counter `++` that wraps by design | **stays with review**: every finding today is intended wrap, so the query would add six rewrites and hold nothing the code gets wrong; an unsigned wrap is defined behaviour, where signed overflow is undefined |
| AV 203, floating point | none found | n/a | n/a | stays with review |
| AV 202 (no float `==`) | JSF AV 202 | n/a | 0 | not added: `-Wfloat-equal` already holds it; a second holder adds nothing |
| AV 208 (no exceptions) | JSF AV 208 | n/a | 0 | not added: `-fno-exceptions` already holds it |
| AV 180 (no lossy implicit conversion) | JSF AV 180 | detects `int` to `unsigned` | **215**, all Eigen expression-template conversions to a base class | rejected: noise; the compiler's conversion warnings ADR 0007 rev 2 C4 names hold it |
| JPL rule 5 (no heap after init) | `JPL_C` heap-memory | flags `malloc`/`calloc` only; **not** `new`, `std::vector`, or `Eigen::MatrixXd` | 0 | holds JPL 5 for a direct `malloc`/`calloc` only |

### Whether the AV 3 `switch` exception is taken

| Option | Holds AV 3 as written | Evidence |
|---|---|---|
| **Exception not taken: a function over 20 fails whatever its complexity comes from** | stricter than the rule as written | M: the query flags a 24-case `switch` on a probe |
| A reasoned suppression before a function whose complexity is one `switch` | yes | rejected: each query is held as written and the suppression mechanism is not run |
| lizard `-m` (modified CCN) | no: does not exempt a switch whose cases return distinct values | M |
| clang-tidy cognitive complexity | a different metric | M |
| A custom query subtracting `case` edges | yes, if written; nothing else covers it | I |
| Raise the threshold | no | n/a |

**Chosen:** the exception is not taken, because each option that holds it is ruled out: a suppression
is not used, no custom query is written, and `-m` does not exempt a switch whose cases return distinct
values (M).

### Licence

CodeQL's licence (R, the bundle's `LICENSE.md`): use is permitted "only with an Open Source Codebase",
and generating databases "for or during automated analysis, CI, or CD" is permitted when that codebase
"is hosted and maintained on GitHub.com". This repository is public and MIT-licensed on GitHub.com.

### Rules left to review, and how a tool could take them

| Rule | Why review holds it | How a tool could take it |
|---|---|---|
| FLP32-C beyond the reach the plan's table states | the stock query tests only a provably negative upper bound for `sqrt`, `log` and `pow` (R, M) | a custom query requiring a guard before each maths call, as F´'s division guard does for `/` (not written: stock coverage is accepted); trapping `FE_INVALID`/`FE_DIVBYZERO` in the test process (`feenableexcept`), which holds flown paths only |
| AV 203 for unsigned wrap | every finding today is an intended counter wrap | CERT INT30-C, at the cost of a rewrite of each intended wrap |
| AV 203 for floating point | no free static check found | UBSan `-fsanitize=float-cast-overflow` in a test build, flown paths only |
| Allocation by `new`, a container, an allocator, or an Eigen dynamic type; any allocation on a path no test flies | the JPL rule 5 query sees `malloc`/`calloc` only (M) | a custom query on `new` expressions and on `Eigen::Dynamic` template arguments in flight files |
| Eigen fixed-size only (repo rule) | no stock query | the custom query above |
| A capacity's comment states worst case and margin; one more asserts | the comment's meaning | none found |

## Consequences

- AV 3, AV 162, signed-integer AV 203, INT33-C, JPL C levels 1 to 4 and F´'s own checks are held by a
  tool on every change; review holds the rules in the review-held table.
- FLP32-C is held in part, as far as the plan's table says. A valid `||` early-return guard or an
  `fmin`/`fmax` clamp draws a false positive; the guard to write instead is an `&&` check of the
  argument before the call, which the query accepts (M).
- Each query is held as written: a finding, a false positive included, is cleared by changing the
  code, and the suppression mechanism is not run, so no suppression comment can take effect. A query is
  excluded only where F´ replaces it or a rule of higher precedence in ADR 0007 rev 2 contradicts it.
- wise-ci's `codeql (c-cpp, manual)` leg runs its own queries over the same build
  ([`codeql-config.yml`](https://github.com/WisewareOrg/wise-ci/blob/6920b0aa4d204307aa4463e596ac2e9474867756/wise_ci/cpp/codeql-config.yml)), among them CERT INT33-C, which flags a divisor
  `FW_ASSERT` guards, JSF AV 202 and CERT INT30-C. Its open alerts block a merge through the
  ruleset's code-scanning rule, and a false positive there is dismissed with its reason (the
  organization's C and C++ standard, the CXX-6 and CXX-7 row; LANG-11), not rewritten. The choice
  above, and the rule that a finding is cleared by changing the code, govern the `code-standard` job's
  run.
- Whether a query detects its rule rests on its authors' tests; a change to a pack or to F´ that stops
  one detecting passes unread.
- The use is licensed while the repository is public and OSI-licensed on GitHub.com.
- Reopens if: the repository goes private or leaves an OSI licence; a pack or F´ upgrade is found to
  have stopped a query detecting its rule; F´ ships a query for a review-held rule; or the plan adopts
  a rule a stock query holds.

## Sources

F´ v4.4.2: `.github/actions/codeql/*.yml`, `.github/codeql/fprime-queries/*.ql` and its query tests.
CodeQL bundle 2.27.7 (`codeql/cpp-queries`, its `LICENSE.md`) and `codeql/cert-c-coding-standards`
2.63.0, read and run on probes.

- [NPR 7150.2D](https://nodis3.gsfc.nasa.gov/npg_img/N_PR_7150_002D_/N_PR_7150_002D_.pdf): SWE-135,
  SWE-185
- [ECSS-Q-ST-80C Rev.2](https://ecss.nl/wp-content/uploads/2025/05/ECSS-Q-ST-80C-Rev.2(30April2025).pdf):
  6.3.4.3
- DO-178C Table A-5, and DO-330 on tool qualification, through the
  [FAA DO-178B/C Differences Tool, rev 010](https://www.faa.gov/sites/faa.gov/files/aircraft/air_cert/design_approvals/air_software/differences_tool.pdf)
- [JSF AV C++ Coding Standards, 2RDU00001 Rev C](https://stroustrup.com/JSF-AV-rules.pdf): AV 3, 162,
  180, 202, 203, 208
- [JPL D-60411 v1.0, external edition](https://yurichev.com/mirrors/C/JPL_Coding_Standard_C.pdf)
- [SEI CERT C Coding Standard, 2016 Edition: INT32-C, INT33-C](https://cmu-sei.github.io/secure-coding-standards/sei-cert-c-coding-standard/rules/integers-int/int33-c/)
  and [FLP32-C](https://cmu-sei.github.io/secure-coding-standards/sei-cert-c-coding-standard/rules/floating-point-flp/flp32-c/)
- [CodeQL Coding Standards](https://github.com/github/codeql-coding-standards): the CERT C pack
- The research artefact on static analyzers for flight C++ (lizard, clang-tidy, Cppcheck, `-fanalyzer`,
  IKOS, Cobra, Infer), read as data
