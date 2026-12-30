# Development plan

How the flight software is built and what its C++ is written to. It joins the two documents
DO-178C keeps apart, the development plan's environment (§11.2) and the code standards (§11.8), as
NASA NPR 7150.2 does with SWE-013 and SWE-061. Which standards the C++ follows, and why those, is
[ADR 0007 rev 2](decisions/0007-write-the-flight-cpp-to-fprime-s-rules-with-jpl-s-and-a-numeric-tier-from-jsf-and-cert.md);
this document holds the rules and settings that follow from it, and changes with them.

## Development environment

- **One toolchain for every host and CI**, pinned in `mise.toml` with checksums in `mise.lock`:
  uv, just, gcc and g++ from one conda-forge install, and the CodeQL bundle that checks the flight
  C++ against its code standard. Python is the version `.python-version` pins, which uv installs
  (python.md LANG-3). Python packages are pinned in `uv.lock`. The README says how to install them.
- **The F´ build refuses any other compiler.** `fsw/fprime/CMakeLists.txt` reads the gcc pin from
  `mise.toml` and stops the configure unless both compilers are conda-forge's gcc at that version.
- **F´ and Eigen** are fetched by git tag into gitignored folders: F´'s tag is in
  `fsw/fprime/fprime-tag`, Eigen's in `fsw/fprime/CMakeLists.txt`.
- **F´ runs with one configuration file overridden**, `fsw/fprime/config-overrides/FpConstants.fpp`: the pinned
  tag's file with `FW_CMD_STRING_MAX_SIZE` changed, so the flight software reads every command text the
  deployment declares (SRS011<!-- Command uplink: as sent -->). A tag bump re-copies it, and
  `fsw/fprime/config_overrides_test.py` fails until it does.

## Code standards

The flight C++ follows the standards [ADR 0007 rev 2](decisions/0007-write-the-flight-cpp-to-fprime-s-rules-with-jpl-s-and-a-numeric-tier-from-jsf-and-cert.md) chose, in its order of precedence. The rules from
them it is held to:

1. **F´'s C++ rules, CPP-1 to CPP-37**
   (`fsw/fprime/lib/fprime/.github/skills/fprime-cpp-design/SKILL.md`). Among them: no dynamic
   memory after initialization (CPP-1), F´'s own containers and arrays over raw storage (CPP-21,
   CPP-22), no exceptions, RTTI, STL or `std::string` (CPP-25).
2. **The JPL Institutional Coding Standard for C, levels 1 to 4, and the Power of Ten**, where F´'s
   rules are silent (CPP-27, which adopts JPL's; JPL's levels 1 to 4 carry the Power of Ten's ten
   rules).
3. **From JSF AV C++:** no mixing of signed and unsigned (AV 162), no implicit conversion that loses
   information (AV 180), no exact comparison of floating-point values (AV 202), no overflow in an
   expression (AV 203), and a cyclomatic complexity of 20 or less per function, a function whose complexity comes from a
   `switch` with many case labels excepted (AV 3).
4. **From SEI CERT C, which CERT C++ applies to C++:** no integer division or remainder by zero
   (INT33-C), and maths-function domain and pole errors prevented by checking the arguments, such as
   `acos` of a dot product that rounds above 1, and range errors detected (FLP32-C).

Editions: JSF AV C++ 2RDU00001 Rev C, December 2005 (<https://stroustrup.com/JSF-AV-rules.pdf>);
JPL D-60411 v1.0 external edition (<https://yurichev.com/mirrors/C/JPL_Coding_Standard_C.pdf>);
Holzmann, The Power of Ten, IEEE Computer 2006 (<https://spinroot.com/gerard/pdf/P10.pdf>); SEI CERT C
Coding Standard, 2016 Edition, rules
[INT33-C](https://cmu-sei.github.io/secure-coding-standards/sei-cert-c-coding-standard/rules/integers-int/int33-c/)
and
[FLP32-C](https://cmu-sei.github.io/secure-coding-standards/sei-cert-c-coding-standard/rules/floating-point-flp/flp32-c/).

**Rules of this repository's own:**

- Eigen in flight code uses fixed-size types only; its run-time-sized types allocate (CPP-1).
- A fixed capacity's comment states the worst case it is sized against and the margin above it, and
  one more than it holds asserts; a framework capacity the deployment overrides keeps the framework's own
  defined rejection, and its comment names that rejection.

## How each rule is held

| Check | Holds |
|---|---|
| F´'s validation set (`-Wall -Wextra -pedantic -Wconversion -Wdouble-promotion -Wshadow -Wold-style-cast`) as errors, over everything compiled | JPL rule 2, no warnings left; AV 162 in part |
| wise-ci's `cpp` check, whose measured run builds `just cpp-test` with GCC's `-Wconversion -Wsign-conversion -Warith-conversion` among its warnings, as errors | AV 180: an implicit conversion that may change a value, a change of sign and arithmetic on a narrow type included |
| `-Wfloat-equal`, `-Wvla`, `-Wduplicated-cond`, `-Wduplicated-branches` and `-Wlogical-op` on every C++ source but F´'s own and its autocoder's `*Ac.cpp` | AV 202; a stack sized at run time, which F´ allows only so its generated ports compile; a condition or branch copied without its edit |
| `-fno-exceptions` and `-fno-rtti` | CPP-25; AV 208 |
| F´'s and Eigen's headers are system headers | The stricter warnings stay off F´'s and Eigen's own code |
| `fsw/fprime/compile_flags_test.py` | Each source is compiled with the flags of its kind, read from the commands ninja runs |
| `lab/allocation_test.py`, and each algorithm's `fprime_test.py` with the `flight_allocations` fixture, judged in wise-ci's coverage run, whose build names every frame; in a `Release` build, which has no debug information, a failure is real and a pass does not see flight code inlined into the pins; skipped under AddressSanitizer, whose `operator new` memray cannot see | No allocation by the flight software after its first step (CPP-1, JPL rule 5, Power of 10 rule 3) |
| CodeQL over the F´ build, with the queries `fsw/fprime/code_standard.qls` lists, judged by `fsw/fprime/code_standard.py` in the `code-standard` job ([ADR 0008 rev 2](decisions/0008-check-the-flight-cpp-against-its-standard-with-codeql-fprime-s-queries-and-the-cert-c-pack.md)) | The rules in *Rules CodeQL holds* below, as far as it says |
| Review | Everything else: among it AV 180 for a conversion to `bool`, `++` or `--` on a type narrower than `int`, and a conversion a system header's template makes; FLP32-C beyond the reach *Rules CodeQL holds* states; AV 203 for unsigned wrap and floating point; an allocation by `new`, a container or an Eigen dynamic type, or on a path no test flies; the repository's own Eigen and capacity rules |

wise-ci's sanitizer and coverage passes read the `Debug` (`-O0`) objects `just cpp-test` builds; the `Release` build
that flies is tested functionally (the `pytest` job, and wise-ci's Python check on `cpp-test`'s closing rebuild) and is
not sanitized.

**Rules CodeQL holds**, each with the queries that hold it ([ADR 0008 rev 2](decisions/0008-check-the-flight-cpp-against-its-standard-with-codeql-fprime-s-queries-and-the-cert-c-pack.md)):

| Rule | Queries | How far |
|---|---|---|
| AV 3 | `cpp/jsf/av-rule-3` | more than the rule: the `switch` exception is not taken, so a function over 20 fails whatever its complexity comes from |
| AV 162 | `cpp/jsf/av-rule-162` | signed and unsigned mixed in arithmetic or comparison |
| AV 203 | `c/cert/signed-integer-overflow` | signed integers only; unsigned wrap and floating point are reviewed |
| INT33-C | `cpp/fprime/division-guard` | a divisor checked by `if` or `FW_ASSERT` passes |
| FLP32-C | `c/cert/unchecked-range-domain-pole-errors` | `acos` and `asin` of an unchecked argument, and a maths call on an argument provably outside its domain; not `sqrt`, `log` or `pow` of an unchecked argument, nor range errors |
| JPL 3 | `cpp/jpl-c/exit-nonterminating-loop`, `cpp/fprime/jpl-c/loop-bounds` | |
| JPL 4 | `cpp/jpl-c/recursion` | |
| JPL 5 | `cpp/jpl-c/heap-memory` | `malloc` and `calloc` only; not `new`, containers or Eigen |
| JPL 7 | `cpp/jpl-c/thread-safety` | |
| JPL 9 | `cpp/jpl-c/avoid-nested-semaphores`, `cpp/jpl-c/avoid-semaphores`, `cpp/jpl-c/out-of-order-locks`, `cpp/jpl-c/release-locks-when-acquired` | |
| JPL 11 | `cpp/jpl-c/simple-control-flow-goto`, `cpp/jpl-c/simple-control-flow-jmp` | |
| JPL 12 | `cpp/jpl-c/enum-initialization` | |
| JPL 13 | `cpp/jpl-c/extern-decls-in-header`, `cpp/jpl-c/limited-scope-file`, `cpp/jpl-c/limited-scope-function`, `cpp/jpl-c/limited-scope-local-hides-global` | |
| JPL 14 | `cpp/fprime/jpl-c/checking-return-values` | assignment-style operators' returns are exempt |
| CPP-32 | `cpp/fprime/jpl-c/checking-return-values` | every ignored return but an assignment-style operator's; CPP-32 asks it for I/O and serialization and leaves display to judgement, so the query holds more than the rule |
| JPL 15 | `cpp/fprime/checking-parameter-values` | pointer dereferences and range-sensitive integer uses only |
| JPL 16 | `cpp/fprime/jpl-c/use-of-assertions-constant`, `cpp/fprime/jpl-c/use-of-assertions-density`, `cpp/fprime/jpl-c/use-of-assertions-non-boolean`, `cpp/fprime/jpl-c/use-of-assertions-side-effect` | `FW_ASSERT` counts as an assertion |
| CPP-29 | `cpp/fprime/jpl-c/use-of-assertions-side-effect` | an `FW_ASSERT` predicate with a side effect: the whole rule; the other three assertion queries hold JPL 16, not CPP-29 |
| JPL 17 | `cpp/fprime/jpl-c/basic-int-types` | plain `char` for strings is exempt |
| JPL 18 | `cpp/jpl-c/compound-expressions` | |
| JPL 19 | `cpp/fprime/jpl-c/no-boolean-side-effects` | |
| JPL 20 | `cpp/fprime/jpl-c/preprocessor-use-ifdef`, `cpp/jpl-c/preprocessor-use`, `cpp/jpl-c/preprocessor-use-partial`, `cpp/jpl-c/preprocessor-use-undisciplined` | |
| JPL 21 | `cpp/jpl-c/macro-in-block` | |
| JPL 22 | `cpp/jpl-c/use-of-undef` | |
| JPL 23 | `cpp/jpl-c/mismatched-ifdefs` | |
| JPL 24 | `cpp/fprime/jpl-c/multiple-stmts-per-line`, `cpp/fprime/jpl-c/multiple-var-decls-per-line` | |
| JPL 25 | `cpp/jpl-c/function-size-limits` | |
| JPL 26 | `cpp/jpl-c/declaration-pointer-nesting` | |
| JPL 27 | `cpp/jpl-c/pointer-dereference-in-stmt` | |
| JPL 28 | `cpp/jpl-c/hidden-pointer-dereference-macro`, `cpp/jpl-c/hidden-pointer-indirection-typedef` | |
| JPL 29 | `cpp/fprime/jpl-c/non-const-function-pointer` | |
| JPL 30 | `cpp/jpl-c/function-pointer-conversions` | |
| JPL 31 | `cpp/jpl-c/includes-first` | |
| CPP-30 | `cpp/fprime/magic-numbers` | more than the rule: the query flags every non-trivial literal, where CPP-30 forbids only one that replaces a named constant without a derivation beside it; the code names every such literal as a constant |
| F´'s own checks, which no JPL or CPP rule numbers | `cpp/fprime/command-response`, `cpp/fprime/compound-statements`, `cpp/fprime/float-loop-control`, `cpp/fprime/for-header-flow-control`, `cpp/fprime/incomplete-code`, `cpp/fprime/internal-port-invoke`, `cpp/fprime/no-blocking-in-isr`, `cpp/fprime/no-blocking-in-sched-handler`, `cpp/fprime/no-file-access-in-critical`, `cpp/fprime/no-float-in-isr`, `cpp/fprime/no-function-decl-in-function`, `cpp/fprime/no-printf`, `cpp/fprime/public-data-member`, `cpp/fprime/switch-case-fallthrough`, `cpp/fprime/switch-default`, `cpp/fprime/unguarded-unsigned-subtraction`, `cpp/fprime/validation-failure-return` | |

Each query id in this document is one the `code-standard` job's CodeQL run must execute, and every query that run
executes is named here; a query it rejects is named in ADR 0008 rev 2, not here. wise-ci's `codeql (c-cpp, manual)`
leg is a second CodeQL run over the same build, with wise-ci's own queries
([`codeql-config.yml`](https://github.com/WisewareOrg/wise-ci/blob/6920b0aa4d204307aa4463e596ac2e9474867756/wise_ci/cpp/codeql-config.yml)); ADR 0008 rev 2 states how its
alerts are held.

The flags are set in `fsw/fprime/CMakeLists.txt`.

**Not taken:**

- **Every warning gcc offers, as errors**, as the Power of Ten rule 10 and JPL rule 2 read.
  `-Wnull-dereference`, `-Wstrict-overflow`, `-Walloc-size-larger-than` and `-Wstack-usage` refuse
  ordinary Eigen matrix arithmetic inlined from Eigen's own code, which nothing here can change;
  `-Wpadded`'s answer changes with the compiler's version; most of the rest is style. This is where
  the build falls short of JPL rule 2's highest level.
- **A compiler warning for allocation** (`-Walloc-size-larger-than=0`). It sees only an allocation
  whose size it can bound in one file, missing `new` reached through another and a container's
  growth.
- **A static analyzer for allocation.** None of the free ones separates startup from a step or sees
  allocation through `new`, a container or Eigen.
- **Locking the allocator after startup and trapping `malloc`.** It replaces the allocator of a
  process Python shares; the test sees the same allocations in the steps it flies.
- **Run-time hardening** (stack protector, fortified libc, control-flow protection). It defends
  against an attacker this process does not have, and costs time in a step.

## Test equipment

The Python bindings that host the flight software (`lab/pins/`, the pybind modules) are test
equipment, not flight code: they may throw, use RTTI and allocate, and their allocations are not
the flight software's.
