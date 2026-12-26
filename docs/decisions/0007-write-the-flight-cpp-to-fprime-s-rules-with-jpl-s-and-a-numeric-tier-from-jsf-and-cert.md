# 0007 — Write the flight C++ to F´'s rules, with JPL's and a numeric tier from JSF and CERT

**Status:** accepted
**Decided:** 2026-12-19 (issue 125 Build the F´ flight software to F´'s rules and warnings, with no allocation after the first step)
**Rev:** 2

## Revisions

- **rev 2** — 2026-12-26 — C4's evidence for option C corrected: in C++ GCC's `-Wconversion` leaves a
  change of sign out, and in both languages arithmetic on a narrow type, so the compiler holds AV 180
  with `-Wsign-conversion` and `-Warith-conversion` beside it; the scores and the choice are unchanged
  (issue 255 WiseGncDesign runs every check through the one wise-ci entry).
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
3. **From JSF AV C++:** the numeric rules AV 162, 180, 202 and 203, and the complexity limit AV 3.
4. **From SEI CERT C, which CERT C++ applies to C++:** INT33-C (integer division by zero) and FLP32-C
   (maths-function domain and range errors).

This is option M below, with JSF AV 3 added. The development plan states each rule as the code is
held to it.

Tiers 3 and 4 exist because tiers 1 and 2 have no numeric rule (JPL's numerics are in the MISRA C
levels its public edition leaves out) and no complexity limit: JPL rule 25 bounds a function's
length, not its decisions. The rules, and the build settings and checks that hold them,
are in the [development plan](../development-plan.md).

## Alternatives considered

Thirteen options were scored against twelve criteria. Evidence marks: **R**, the source's own text
was read; **S**, read through a summary or a search snippet, its wording not verified; **I**,
inferred. Copyrighted standards are paraphrased with the clause to look up.

### Criteria

Published practice asks for a coding standard and evidence of conformance, but names none:
NPR 7150.2D SWE-061 (4.4.3) and SWE-185 (3.11.7), ECSS-Q-ST-80C 6.3.4, DO-178C §11.8 and Table A-5,
and MISRA Compliance:2020. The criteria come from those and from the goals of readable,
maintainable and fast.

| # | Criterion | Why it is a criterion | Source |
|---|---|---|---|
| C1 | **Fit with F´** | The code calls F´'s APIs and takes F´'s types: `U32`; `FwSizeType`, which is `U64` on this platform; `FwIndexType`, which is `I16` (F´ `cmake/platform/unix/Platform/PlatformTypes.fpp`). It follows F´'s patterns. A standard that contradicts F´ makes the code speak two idioms, or forces a deviation at every F´ call | ECSS-Q-ST-80C 6.3.4.2; MISRA Compliance:2020 section 6; goal *maintainable* |
| C2 | **Written for C++, and which version** | The code is C++14 (F´ CPP-5). A rule written for C, or for an older C++, must be translated by its reader, and agents and the reviewer can translate it differently | DO-178C 11.8 (language and subset); NPR SWE-061 "define" |
| C3 | **Readable without purchase** | The rule text must be in an agent's context, and the repository must be able to cite it. A sold text, licensed to one named reader, can be neither | NPR SWE-061 "adhere"; MISRA Compliance:2020 2.3 (training) |
| C4 | **A free tool checks it, and how much** | One reviewer cannot hold a hundred rules by eye. Whatever a tool decides, the reviewer does not have to | NPR SWE-185, SWE-135; ECSS-Q-ST-80C 6.3.4.3, 6.3.4.6; MISRA Compliance:2020 2.6, 3.5; DO-178C Table A-5 |
| C5a | **No allocation after initialization** | A hard constraint, for performance | Power of Ten rule 3; JPL rule 5 |
| C5b | **Determinism**: bounded loops, no recursion, no exceptions or RTTI | *Performant*: a frame of bounded, predictable time | JPL rules 3, 4; Power of Ten rules 1, 2; JSF AV 208 |
| C5c | **Numerics**: six hazards of GNC code | GNC is floating-point arithmetic indexed by integers. The six hazards scored: (1) exact floating-point comparison, (2) lossy implicit conversion, (3) signed and unsigned mixed, (4) overflow, (5) integer division by zero, (6) domain errors in maths functions (`acos` of a dot product above 1, `sqrt` of a negative) | ECSS-E-ST-40C Rev.1 5.8.3.5 and Annex U (overflow, division by zero) [S]; JSF AV 202, 203 |
| C6 | **Flight or safety-critical heritage** | A rule set that has flown has already met reviewers like this one | NASA handbook SWE-185 examples |
| C7 | **Readability provisions** | *Readable* is the first goal, and here the standards differ most. Some set naming, size and complexity rules; others leave style to a separate guide | DO-178C 11.8; ECSS-Q-ST-80C 6.3.4.1; MISRA Compliance:2020 2.4 |
| C8 | **Currency** | *Maintainable*: a frozen or superseded standard, or one pinned to an older C++, ages with the code. A living document with no versions cannot be cited at a revision | Goal; this repo's rule that a citation pins a revision (`docs/decisions/README.md`) |
| C9 | **Review load** | One engineer reviews agent output. Whether review against the standard actually happens depends on how many rules it holds, and how many of them F´ already settles or makes moot | MISRA Compliance:2020 3.5; JPL's choice of rules a tool can check [S] |
| C10 | **Run-time cost of compliance** | *Performant*: some standards expect exceptions, bounds-checked access or checks on every operation, and these cost time in a frame | Goal |

**Scores.** 3 = meets the criterion well; 2 = meets it with a named gap; 1 = weak; 0 = fails it or
contradicts it. For C5c the score counts hazards covered: 5 or 6 scores 3, 4 scores 2, 2 or 3 scores
1, and 0 or 1 scores 0. The scores are unweighted. The
decision turns on C5c among the options that pass the two gates below.

**Two criteria are gates.** An option that fails C1 or C3 cannot be followed by agents writing F´
code, nor cited by the review that checks them. That removes D, E, H, I and K whatever their scores.

### Options

| | Option | What it is |
|---|---|---|
| A | **F´'s rules alone** | CPP-1 to CPP-37 (F´ v4.4.2 `.github/skills/fprime-cpp-design/SKILL.md`) and F´'s style guide (CPP-26). JPL C applies only where a CPP rule cites it (CPP-27, CPP-34) |
| B | **F´ + JPL C + Power of Ten, as F´ adopts JPL** | A, plus JPL D-60411 v1.0 LOC-1 to LOC-4 (rules 1 to 31) and the Power of Ten, binding where F´ is silent. F´'s CI checks the JPL rules with CodeQL's `JPL_C` pack and F´'s own refinements (`.github/actions/codeql/jpl-standard-pack-*.yml`, `.github/codeql/fprime-queries/`) [R] |
| C | **B + JSF AV 162, 180, 202, 203** | B, with its numeric tier from JSF |
| D | **JSF AV C++ in full** | Lockheed Martin 2RDU00001 Rev C, December 2005, AV rules 1 to 221 |
| E | **MISRA C++:2023** | MISRA, October 2023, sold as "TC1:2026" (corrigenda only, no new guidelines). 179 guidelines, C++17 |
| F | **AUTOSAR C++14** | AUTOSAR document 839, R17-03 to R19-03. Later releases to R22-11 ship identical bytes. 397 rules (253 new A-rules, 144 M-rules adopted from MISRA C++:2008) |
| G | **SEI CERT C++ (2016)** | 83 rules, plus the CERT C rules it says apply to C++ |
| H | **C++ Core Guidelines** | Stroustrup and Sutter, a living document of about 477 rule IDs, with the GSL |
| I | **High Integrity C++ 4.0** | PRQA (Perforce), 3 October 2013. 155 rules, C++11 |
| J | **B + CERT's numeric rules** | B, with its numeric tier from CERT instead of JSF: INT30-C to INT34-C, FLP32-C, FLP34-C and FLP36-C, which CERT C++ says apply to C++ |
| K | **B + MISRA C++:2023's numeric rules** | B, with its numeric tier from MISRA C++:2023: 7.0.5 and 7.0.6 (signedness and narrowing), 4.1.3 (undefined behaviour, signed overflow among it) |
| L | **B + AUTOSAR's numeric rules** | B, with its numeric tier from AUTOSAR: M6-2-2 (floating-point equality), M5-0-3 to M5-0-9 (conversions and signedness), A4-7-1 (no data loss: overflow, wrap), A5-6-1 (division by zero), A0-4-4 (maths function domain errors) |
| M | **C + CERT INT33-C and FLP32-C** *(chosen, with JSF AV 3)* | C plus the two rules that close its numeric gaps: integer division by zero and maths function domain and range errors |

### Scores

Columns: C1 F´ fit, C2 C++ version, C3 free text, C4 free checker, C5a allocation, C5b determinism,
C5c numerics, C6 heritage, C7 readability, C8 currency, C9 review load, C10 run-time cost.

| Option | C1 | C2 | C3 | C4 | C5a | C5b | C5c | C6 | C7 | C8 | C9 | C10 | Sum /36 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A F´ alone | 3 | 3 | 3 | 1 | 3 | 2 | 0 | 2 | 2 | 3 | 3 | 3 | 28 |
| B F´ + JPL + P10 | 3 | 2 | 3 | 2 | 3 | 3 | 0 | 3 | 2 | 2 | 2 | 3 | 28 |
| C B + JSF numerics | 3 | 2 | 3 | 2 | 3 | 3 | 2 | 3 | 2 | 2 | 2 | 3 | 30 |
| D JSF in full | 0 | 1 | 3 | 1 | 3 | 2 | 2 | 3 | 3 | 0 | 1 | 3 | 22 |
| E MISRA C++:2023 | 1 | 1 | 0 | 3 | 1 | 1 | 1 | 1 | 1 | 3 | 1 | 3 | 17 |
| F AUTOSAR C++14 | 1 | 3 | 2 | 3 | 2 | 1 | 3 | 1 | 1 | 0 | 0 | 2 | 19 |
| G CERT C++ | 2 | 3 | 3 | 3 | 0 | 0 | 3 | 1 | 0 | 2 | 2 | 3 | 22 |
| H Core Guidelines | 0 | 2 | 3 | 1 | 1 | 0 | 2 | 0 | 3 | 2 | 0 | 1 | 15 |
| I HIC++ 4.0 | 0 | 2 | 2 | 0 | 0 | 1 | 1 | 0 | 2 | 1 | 1 | 2 | 12 |
| J B + CERT numerics | 3 | 2 | 3 | 2 | 3 | 3 | 3 | 2 | 2 | 2 | 2 | 3 | 30 |
| K B + MISRA numerics | 3 | 2 | 0 | 2 | 3 | 3 | 1 | 2 | 2 | 2 | 2 | 3 | 25 |
| L B + AUTOSAR numerics | 3 | 2 | 2 | 2 | 3 | 3 | 3 | 2 | 2 | 1 | 2 | 3 | 28 |
| **M C + INT33-C, FLP32-C (chosen)** | 3 | 2 | 3 | 2 | 3 | 3 | 3 | 3 | 2 | 2 | 2 | 3 | **31** |

The sums are a guide only; the gates and C5c decide it. M was scored without JSF AV 3, whose
complexity limit was a separate choice (below); adding it would raise M's C7 at
most, so the choice stands [I].

### Evidence, criterion by criterion

#### C1 Fit with F´

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A | 3 | F´'s own rules, written for the components this code is | R |
| B | 3 | F´ adopts JPL C itself (CPP-27; CPP-34 cites it for loop bounds) and checks it in its own CI with refinements for F´'s idiom, for example `FprimeLoopBounds.ql` accepting range-based `for`. Friction: JPL rule 1 names C99, and F´ exempts its autocode from rules 16, 20 and 25 (`jpl-standard-known-autocode-issues.yml`) | R |
| C | 3 | The four JSF rules contradict no CPP rule. Friction: AV 162 forbids mixing signed and unsigned, and F´ hands code `FwSizeType` (`U64`) and `FwIndexType` (`I16`) side by side. `-Wsign-conversion` found nine such sites in this code, fixed with no result changed (the usual fix is a cast) | R (rules, types); S (the nine sites) |
| D | 0 | Contradicts F´: AV 8 requires ISO/IEC 14882:2002 (CPP-5 is C++14); AV 175 requires `0` for null (CPP-6 requires `nullptr`); AV 163 bans unsigned arithmetic (F´'s `U32`, `FwSizeType`); AV 16 allows only DO-178B level A certifiable libraries (Eigen is not); AV 22 bans `<stdio.h>` | R |
| E | 1 | Presupposes exceptions may be used (rules 18.x). 11.3.1 (advisory) discourages array-typed variables, where F´'s CPP-1 prefers `U8 m_scratch[N]`. 21.6.2 wants dynamic memory managed automatically. 8.2.5 bans `reinterpret_cast` outright, where CPP-10 allows it with a justification. F´, its autocode and Eigen are adopted code, so every violation in them needs a reviewed deviation (MISRA Compliance:2020 6.4). A 2018 MISRA forum user reports that Eigen, Armadillo and Blaze all raise too many MISRA findings | S (rule titles from CodeQL metadata; forum thread is a search snippet); R (MISRA Compliance) |
| F | 1 | Allows exceptions, heap, lambdas and variadic templates (section 3.1, table 3.1). A18-1-1 bans C-style arrays (F´'s CPP-1 pattern). A27-0-4 bans C-style strings (F´ constructors take `const char* compName`). A15-3-3 requires `main` and task mains to catch everything, which cannot be written under F´'s CPP-25 | R |
| G | 2 | Contradicts no CPP rule. About half its rules govern features F´ bans and are moot: the ERR chapter assumes exceptions, STR covers `std::string`, CTR covers containers, and MEM assumes the heap | R |
| H | 0 | Prefers exceptions (E.25 note; NR.3), lambdas (F.50, ES.28), STL containers and `std::string` (SL), and the GSL (`span`, `owner`, `narrow`); F´ forbids all of these (CPP-7, CPP-25). Targets C++20/17 | R |
| I | 0 | 3.3.1 forbids variables of static storage duration and prefers state on the heap or in a pool, against CPP-1 and F´'s static topology instances. 5.3.2 allows `new`/`delete` freely | R (archived rule pages) |
| J | 3 | B, plus CERT INT and FLP rules that do not touch F´'s idiom | R |
| K | 3 | B, plus MISRA conversion rules that do not touch F´'s idiom | S |
| L | 3 | B, plus AUTOSAR numeric rules that do not touch F´'s idiom | R |
| M | 3 | C, plus INT33-C, which F´'s own `FprimeDivisionGuard.ql` already checks, and FLP32-C | R |

#### C2 Written for C++, and which version

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A | 3 | C++14 (CPP-5) | R |
| B | 2 | JPL D-60411 and the Power of Ten are written for C (JPL rule 1: ISO/IEC 9899:1999). F´ carries JPL across "where applicable" (CPP-27); JPL's levels 1 to 4 carry the Power of Ten, and the reader has to translate | R |
| C | 2 | As B. The four JSF rules are C++03-era but do not depend on the language version | R |
| D | 1 | C++03 (AV 8). It predates `nullptr`, `constexpr`, `override` and `= delete`, which F´ requires (CPP-6, CPP-11, CPP-15, CPP-17) | R |
| E | 1 | C++17. Rule 4.1.1 requires conformance to ISO/IEC 14882:2017, so a C++14 build is a deviation from a required rule. No MISRA text on applying the standard to C++14 was found | S (CodeQL rule title; MISRA announcement read) |
| F | 3 | C++14 (A1-1-1: ISO/IEC 14882:2014) | R |
| G | 3 | Written for C++14 (scope page) | R |
| H | 2 | Targets C++20 and C++17, and says most of it also applies to C++14 and C++11 | R |
| I | 2 | C++11 (rule 1.1). C++14 additions are not addressed | R |
| J, K, L, M | 2 | The base is B. The numeric tier is C++14 (CERT), C++17 (MISRA), C++14 (AUTOSAR) or C++03 (JSF), with CERT added for M | R (S for K) |

#### C3 Readable without purchase

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A | 3 | In F´'s public tree, MIT-licensed | R |
| B | 3 | D-60411 v1.0 is JPL's "revision for external distribution" (version history). It omits LOC-5 and LOC-6, which are MISRA C:2004 material. F´ links a third-party mirror, and the handbook lists the official copy as NASA-internal (SPAN). The Power of Ten is free | R |
| C | 3 | As B. JSF AV carries Distribution Statement A, approved for public release, and is free from stroustrup.com | R |
| D | 3 | As C | R |
| E | 0 | Sold: a PDF from GBP 15, single named user, not shareable, on-screen only. Corporate, shared and tool use need a separate MISRA licence | R (MISRA store and announcement) |
| F | 2 | Free PDF, but the 144 M-rules appear by ID and title only, and their full text is in MISRA C++:2008, which is sold. The page footer reads "AUTOSAR CONFIDENTIAL". Reproduction is allowed unmodified, for information only. The disclaimer says the document was not tested outside automotive use | R |
| G | 3 | Free wiki and Markdown source (`cmu-sei/secure-coding-standards`). The 2016 PDF could not be downloaded | R |
| H | 3 | Free, MIT-style licence | R |
| I | 2 | Free behind a Perforce request form. The 2013 web pages survive only in archive copies | R |
| J | 3 | B, plus CERT, which is free | R |
| K | 0 | Its numeric tier is in the sold text | R |
| L | 2 | AUTOSAR's A-rules are free, but M6-2-2 and M5-0-x are title only, with their text in sold MISRA C++:2008 | R |
| M | 3 | C, plus CERT, which is free | R |

#### C4 A free tool checks it, and how much

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A | 1 | F´ ships an agent review skill that maps each CPP rule to a finding class (SKILL.md section 2), so most CPP rules are review items. A few are checked by tools: CPP-9 (`-Wold-style-cast`), CPP-25 (`-fno-exceptions`, `-fno-rtti`), CPP-6 (`modernize-use-nullptr` in F´'s `.clang-tidy`), and CPP-29 and CPP-32 (F´'s CodeQL queries) | R |
| B | 2 | CodeQL's `JPL_C` pack covers JPL rules 3 to 31 in part, with 32 F´ refinement queries (`fprime-queries/*.ql`). F´ gates its own CI on it. CodeQL is free for this repository, which is public and MIT-licensed. Rule 2 is held by the compiler | R (configuration, queries); S (CodeQL CLI terms) |
| C | 2 | B. No free JSF checker exists. Compiler warnings hold AV 180 (`-Wconversion`, `-Wsign-conversion` and `-Warith-conversion`), AV 162 in part (`-Wsign-compare`) and AV 202 (`-Wfloat-equal`). AV 180 needs all three in C++: GCC 16.2.0's manual (read 2026-12-25) says `-Wconversion` warns for "implicit conversions that may alter a value", that in C++ a conversion between signed and unsigned is reported only with `-Wsign-conversion`, and that a conversion from arithmetic on a small type back to that type is reported only with `-Warith-conversion`. Not reported by any of them: a conversion to `bool`, `++` or `--` on a type narrower than `int`, and a conversion a system header's template makes. AV 203 has no static free check; UBSan catches signed overflow at run time | R (development plan; GCC manual); S (no JSF checker) |
| D | 1 | No free JSF checker; the compiler holds a handful of rules | S |
| E | 3 | CodeQL Coding Standards implements 175 of 179, the other three being compiler-checked. It is ISO 26262-qualified as distributed, validated for C++14 and C++17 on gcc 8.4 and clang 10. Open-source Cppcheck and clang-tidy have no MISRA C++ | R |
| F | 3 | CodeQL implements 370 of 397 (372 supportable) | R |
| G | 3 | CodeQL implements 82 of 83. clang-tidy has 42 `cert-` checks, all aliases, about 18 of them for C++ rules | R |
| H | 1 | clang-tidy has 43 `cppcoreguidelines-` checks against about 477 rules. Visual Studio's checker is not free on Linux | R |
| I | 0 | clang-tidy removed its `hicpp-` module in LLVM 23.1.0 (August 2026). CodeQL and Cppcheck have none | R |
| J | 2 | B; CodeQL's CERT pack checks its numeric tier | R |
| K | 2 | B; CodeQL's MISRA pack checks its numeric tier | R |
| L | 2 | B; CodeQL's AUTOSAR pack checks its numeric tier | R |
| M | 2 | C; CodeQL's CERT pack checks INT33-C and FLP32-C, and F´'s `FprimeDivisionGuard.ql` already checks integer division | R |

#### C5a No allocation after initialization

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A, B, C, J, K, L, M | 3 | CPP-1. B adds JPL rule 5 and the Power of Ten rule 3, which say the same | R |
| D | 3 | AV 206 bans free-store allocation after initialization (placement new only in low-level memory routines) | R |
| E | 1 | 21.6.1 is advisory: dynamic memory should not be used. It is not keyed to initialization, and would need re-categorising (MISRA Compliance:2020 5.1) | S |
| F | 2 | Allows the heap conditionally. A18-5-5 asks for a deterministic allocator with a worst-case execution time. A18-5-7 confines a non-real-time allocator to non-real-time phases, with start-up allocation as the compliant example. This is close to the constraint, but allows allocation in a frame if the allocator is deterministic | R |
| G | 0 | No MEM rule restricts when allocation happens. All MEM rules assume the heap is in use. The introduction says safety-critical systems may add such a requirement | R |
| H | 1 | R.5 prefers scoped objects. No rule bans the heap; the E.25 note says flight control software typically bans it | R |
| I | 0 | 3.3.1 points state to the heap or a pool; no rule restricts allocation | R |

#### C5b Determinism

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A | 2 | CPP-34 (provable loop bounds), CPP-25 (no exceptions or RTTI). No recursion rule except through CPP-27 | R |
| B, C, J, K, L, M | 3 | A, plus JPL rules 3 (loop bounds), 4 (no recursion), 7 (no task delays for synchronisation), 9 (semaphores and locks) and 11 (no `goto`, `setjmp`) | R |
| D | 2 | AV 208 (no exceptions) and AV 119 (no recursion, with an exception for provable resources). No loop-bound rule | R |
| E | 1 | 8.2.10 (no recursion). Exceptions permitted. No loop-bound rule | S |
| F | 1 | A7-5-2 (no recursion). A15-0-7 permits exceptions if their worst-case time is deterministic, and notes that gcc and clang allocate the thrown object. A5-2-1 (advisory) discourages `dynamic_cast`. No loop-bound rule | R |
| G | 0 | No rule on determinism, timing or loop bounds | R |
| H | 0 | Prefers exceptions. Per.19 asks for predictable memory access. No loop-bound or recursion rule | R |
| I | 1 | 5.2.2 (no recursion). Exceptions presupposed. No loop-bound rule | R |

#### C5c Numerics (hazards 1 to 6, defined under Criteria)

| Opt | Score | Covered | Evidence | Mark |
|---|---|---|---|---|
| A | 0 | none | CPP-3 fixes type widths only. F´'s CodeQL queries check integer division and float loop control without a written rule | R |
| B | 0 | none | JPL LOC-1 to LOC-4 has no numeric rule; those rules were in the MISRA C levels (LOC-5, LOC-6) that the public edition omits | R |
| C | 2 | 1, 2, 3, 4 | AV 202 (float equality), AV 180 (lossy implicit conversion), AV 162 (signed/unsigned), AV 203 (overflow and underflow). No division by zero, no domain errors | R |
| D | 2 | 1, 2, 3, 4 | As C, plus AV 197 (no float loop counters) and AV 209 (sized types) | R |
| E | 1 | 2, 3, 4 | 7.0.5, 7.0.6, 4.1.3. No floating-point equality rule among the 175 implemented. Whether 4.1.3 covers division by zero is not confirmed | S |
| F | 3 | 1 to 6 | M6-2-2, M5-0-3 to M5-0-9, A4-7-1, A5-6-1, A0-4-4 | R |
| G | 3 | 2, 3 in part, 4, 5, 6 | INT30-C, INT31-C (covering signedness), INT32-C, INT33-C, FLP32-C, FLP34-C, FLP36-C. No floating-point equality rule | R |
| H | 2 | 2, 3, 4, 5 | ES.46 (narrowing), ES.100 to ES.105. No floating-point comparison rule | R |
| I | 1 | 1, 2, 4 | 5.7.1 (no exact float results), 4.2.2 (no data loss), 4.3.x (float narrowing) | R |
| J | 3 | 2, 3 in part, 4, 5, 6 | CERT's tier as G | R |
| K | 1 | 2, 3, 4 | MISRA's tier as E | S |
| L | 3 | 1 to 6 | AUTOSAR's tier as F. Rule text for 1 and 3 is title only | R |
| M | 3 | 1 to 6 | C's four, plus INT33-C and FLP32-C | R |

No standard read has a rule on floating-point division by zero or NaN propagation [R/I].

#### C6 Flight or safety-critical heritage

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A | 2 | F´ has flown on ISS-RapidScat, ASTERIA, Ingenuity, Lunar Flashlight, NEA Scout and others. The numbered rules date from 2026, though F´'s v3.1.0 style guide held the same core: no exceptions, no RTTI, rules derived from JPL | S (missions); R (v3.1.0 guide) |
| B | 3 | The JPL C standard was used on MSL and MER, and F´ adopts it | S |
| C | 3 | B, plus JSF AV, which the document says is required for F-35 air vehicle C++. The handbook lists JSF "for safety-critical and aerospace-focused systems" | R |
| D | 3 | As C | R |
| E | 1 | The handbook names MISRA C++ as an example. N7 Space says it is adopting MISRA C++:2023 on one project; that is a statement of intent. No flight mission found | R (handbook, N7 slides); I (none found) |
| F | 1 | Automotive origin. The handbook names it as an example, and N7 traced to it. No flight mission found | R; I |
| G | 1 | Security heritage. The handbook names it under secure coding. No flight mission found | R; I |
| H | 0 | No flight use found. N7 Space used it as a source for tracing | R; I |
| I | 0 | No flight or aerospace use found; the only evidence is vendor claims | R; I |
| J, K, L | 2 | B's heritage; the numeric tier has none in flight | R |
| M | 3 | C's heritage; two security-heritage rules added | R |

#### C7 Readability provisions

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A | 2 | F´'s style guide sets naming (`m_` members, camelCase functions, PascalCase types, `this->`), though projects are "recommended ... but are not required" to follow it. CPP-8 (`constexpr` over `#define`), CPP-13 (references), CPP-30 (no unexplained literals), CPP-35 to CPP-37 (readable outcomes and events). No size or complexity limit | S (style guide, through a summarising fetch); R (CPP rules) |
| B, C, J, K, L, M | 2 | A, plus JPL LOC-4 Code Clarity: rule 24 (one statement per line), rule 25 (functions of at most about 60 lines and 6 parameters; a *should*), rules 20 to 23 (preprocessor). No complexity limit | R |
| D | 3 | Naming rules (section 4.9), AV 1 (200 logical lines per function), AV 3 (cyclomatic complexity at most 20, with a switch exception), comment rules (4.14) | R |
| E | 1 | Style is outside MISRA's scope (MISRA Compliance:2020 2.4). No size or complexity rule among the 175 implemented | R; S |
| F | 1 | A1-4-1 asks the project to define code metrics and their limits, and sets none | R |
| G | 0 | Security only | R |
| H | 3 | NL (naming and layout, 20 rules), F.2 and F.3 (one operation per function; suggests 60 lines and about 10 paths), P.1 and P.3 (express intent) | R |
| I | 2 | 8.3.1 (cyclomatic complexity), 8.3.2 (static path count), 8.2.2 (parameter count); thresholds not read | R (titles) |

#### C8 Currency

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A | 3 | Maintained in F´ v4.4.2 (2026) | R |
| B | 2 | JPL C is frozen at 2009 and the Power of Ten at 2006, but F´ maintains its adoption: its CodeQL refinements are from 2026 | R |
| C | 2 | As B; JSF frozen at 2005 | R |
| D | 0 | Frozen at 2005, on C++03 | R |
| E | 3 | Current; TC1:2026 | R |
| F | 0 | Its own scope section calls it obsolete and handed to MISRA | R |
| G | 2 | The 2016 edition is the last release, but the wiki was still edited in December 2026 | R (repository history); I (2016 being the last release) |
| H | 2 | Living, with a commit in November 2026, but "not versioned in practice" (N7 Space), so it cannot be cited at a revision | R |
| I | 1 | 2013, with nothing newer found, and its free checker removed | R; I (nothing newer) |
| J | 2 | As B | R |
| K | 2 | As B, with a current numeric tier | R |
| L | 1 | Its numeric tier comes from an obsolete document | R |
| M | 2 | As C | R |

#### C9 Review load

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A | 3 | 37 rules, each mapped to a finding class | R |
| B | 2 | About 68: 37 plus JPL's 31, with the Power of Ten overlapping JPL. Several JPL rules restate CPP rules | R |
| C | 2 | About 72 | R |
| D | 1 | 221 | R |
| E | 1 | 179 | R |
| F | 0 | 397 | R |
| G | 2 | 83, about half of them moot under F´ | R; I (the half) |
| H | 0 | About 477 | R |
| I | 1 | 155 | R |
| J, K, L, M | 2 | About 72 to 80 | R |

#### C10 Run-time cost of compliance

| Opt | Score | Evidence | Mark |
|---|---|---|---|
| A, B, C, J, K, L, M | 3 | No rule needs a run-time mechanism. JPL rules 15 and 16 (parameter checks, assertions) add a branch each, which is negligible beside Eigen arithmetic | R (rules); I (cost) |
| D | 3 | AV 216 warns against premature optimisation, and no rule adds run-time machinery | R |
| E | 3 | Permits exceptions but requires none | S |
| F | 2 | Designed around exceptions as the error mechanism (A15-0-1 and the rest), though they are not mandated | R |
| G | 3 | The ERR rules apply only where exceptions are used. The INT rules require the absence of overflow, not a check on every operation | R; I |
| H | 1 | Prefers exceptions, and checked access (`gsl::narrow` throws; bounds-checked `span`) | R |
| I | 2 | Points state to the heap or a pool (3.3.1) | R |

### Why the others lost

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

### What could not be confirmed

- **MISRA C++:2023 was not read** (sold). Its rule titles, categories and count come from CodeQL's
  metadata for 175 of the 179 guidelines. Not confirmed:
  - whether it says how to apply it to C++14;
  - whether it formally supersedes MISRA C++:2008;
  - whether it has any rule on floating-point equality, loop bounds or complexity (CodeQL's list
    shows none);
  - whether 4.1.3 covers division by zero.
- **HIC++ 4.0's PDF was not obtained**; it is form-gated. Its rule pages were read only partly, from
  2018 archive copies, so its RTTI rule, complexity thresholds and terms of use are unread. No later
  version was found, but none was proved not to exist.
- **DO-178C 11.8 and Table A-5 were not read**; they are paywalled. They are described from
  secondary summaries.
- **The CodeQL CLI licence** came through a summarising tool. Its terms (free for OSI-licensed code
  on GitHub) apply to this repository, which is public and MIT-licensed. Read the licence before
  relying on it.
- **No flight mission was found** that cites MISRA C++ (any edition), AUTOSAR C++14, HIC++, CERT C++
  or the Core Guidelines. No source was found naming the C++ standard used for Orion, Mars 2020,
  Ingenuity's flight build, CADRE or SpaceX.
- **GSFC 582-2003-004, ESA BSSC(2000)1 and N7 Space's guideline set** were not read.
- **The official JPL D-60411** is NASA-internal. F´ and this study use the external-distribution
  edition, from a mirror.
- **SEI's 2016 CERT C++ PDF** could not be downloaded. The 83-rule count comes from the source
  repository and CodeQL. That 2016 is the last formal release is an inference.
- **Whether AUTOSAR's document is still hosted from R23-11 onward** is unsettled: the URLs tried
  returned 404.
- **F´'s style guide** was read through a summarising tool.
- **The coverage figures for CodeQL's `JPL_C` pack** come from a summary, not a run.

## Consequences

- Every rule has a free text, so an agent can read the rule it writes to and a review can cite it.
- No layer covers floating-point division by zero or NaN propagation; review holds them.
- The code makes no conformance claim a third party would recognise against MISRA, AUTOSAR or CERT.
- Reopens if: an external conformance claim is needed (a DO-178C level, safety-critical
  classification under NPR 7150.2D, or a customer review under ECSS-Q-ST-80C), which points to
  MISRA C++:2023 bought with its deviations; F´ adopts another standard or a numeric tier of its own;
  F´ moves past C++14; N7 Space's guidelines become readable; or a floating-point division or NaN
  defect reaches review.

## Sources

F´ v4.4.2: `.github/skills/fprime-cpp-design/SKILL.md`, `.github/actions/codeql/*.yml`,
`.github/codeql/fprime-queries/*.ql`, `.clang-tidy`, `cmake/platform/unix/Platform/PlatformTypes.fpp`.

- [NPR 7150.2D](https://nodis3.gsfc.nasa.gov/npg_img/N_PR_7150_002D_/N_PR_7150_002D_.pdf): 3.11.6,
  3.11.7, 4.4.3, 4.4.4, 3.7.5
- [NASA-STD-8739.8B](https://standards.nasa.gov/sites/default/files/standards/NASA/B/0/NASA-STD-87398-Revision-B.pdf)
- NASA Software Engineering Handbook: SWE-185, SWE-207, SWE-061 and topic 9.03, through swehb.nasa.gov
  short links
- [ECSS-Q-ST-80C Rev.2](https://ecss.nl/wp-content/uploads/2025/05/ECSS-Q-ST-80C-Rev.2(30April2025).pdf):
  6.3.4.1 to 6.3.4.8
- [MISRA Compliance:2020](https://misra.org.uk/app/uploads/2021/06/MISRA-Compliance-2020.pdf):
  2.3 to 2.6, 3.3, 3.5, 5.1, 6.1 to 6.5
- [FAA DO-178B/C Differences Tool, rev 010](https://www.faa.gov/sites/faa.gov/files/aircraft/air_cert/design_approvals/air_software/differences_tool.pdf)
- [JSF AV C++ Coding Standards, 2RDU00001 Rev C](https://stroustrup.com/JSF-AV-rules.pdf): AV 1, 3, 8,
  16, 22, 119, 162, 163, 175, 180, 197, 202, 203, 206, 208, 209, 216, sections 4.2 and 4.9
- [JPL D-60411 v1.0, external edition](https://yurichev.com/mirrors/C/JPL_Coding_Standard_C.pdf):
  rule summary, LOC table
- [Holzmann, The Power of Ten](https://spinroot.com/gerard/pdf/P10.pdf)
- [MISRA C++:2023 product page](https://misra.org.uk/product/misra-cpp2023/);
  [announcement thread](https://forum.misra.org.uk/showthread.php?tid=1668)
- [AUTOSAR C++14 Guidelines, R19-03](https://www.autosar.org/fileadmin/standards/R19-03_R1.0.0/AP/AUTOSAR_RS_CPP14Guidelines.pdf):
  sections 3, 5.1, A1-1-1, A1-4-1, A4-7-1, A5-6-1, A0-4-4, A15-0-7, A18-1-1, A18-5-5, A18-5-7,
  A27-0-4, M6-2-2, M5-0-x
- [SEI CERT C Coding Standard, 2016 Edition: INT33-C](https://cmu-sei.github.io/secure-coding-standards/sei-cert-c-coding-standard/rules/integers-int/int33-c/) and [FLP32-C](https://cmu-sei.github.io/secure-coding-standards/sei-cert-c-coding-standard/rules/floating-point-flp/flp32-c/)
- [SEI CERT C++, wiki source](https://github.com/cmu-sei/secure-coding-standards): scope page, MEM,
  ERR, INT and MSC indexes, DCL54-CPP
- [C++ Core Guidelines](https://github.com/isocpp/CppCoreGuidelines): E.25 to E.27, NR.3, R.5, F.2,
  F.3, ES.100 to ES.107, Per, NL, GSL
- [HIC++ 4.0, Perforce](https://www.perforce.com/resources/qac/high-integrity-cpp-coding-rules), and
  2018 archive copies of codingstandard.com: 3.3.1, 4.2.2, 5.2.2, 5.3.2, 5.7.1, 8.3.1
- [CodeQL Coding Standards](https://github.com/github/codeql-coding-standards): user manual (coverage
  counts, validation scope), `iso_26262_tool_qualification.md`
- [clang-tidy check list](https://clang.llvm.org/extra/clang-tidy/checks/list.html) and the LLVM
  23.1.0 release notes (`hicpp` removal)
- [N7 Space, C++20 for flight software, ESA ADCSS 2024](https://indico.esa.int/event/532/contributions/9801/attachments/6214/11039/2.%20CPP-N7S-ADCSS-001.pdf):
  slides 2, 10 to 13, 22, 27
- F´ v3.1.0 `docs/UsersGuide/dev/code-style.md`; [F´ style guidelines wiki](https://github.com/nasa/fprime/wiki/F%C2%B4-Style-Guidelines)
