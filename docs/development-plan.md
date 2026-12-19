# Development plan

How the flight software is built and what its C++ is written to. It joins the two documents
DO-178C keeps apart, the development plan's environment (§11.2) and the code standards (§11.8), as
NASA NPR 7150.2 does with SWE-013 and SWE-061. Which standards the C++ follows, and why those, is
[ADR 0007 rev 1](decisions/0007-write-the-flight-cpp-to-fprime-s-rules-with-jpl-s-and-a-numeric-tier-from-jsf-and-cert.md);
this document holds the rules and settings that follow from it, and changes with them.

## Development environment

- **One toolchain for every host and CI**, pinned in `mise.toml` with checksums in `mise.lock`:
  Python, uv, just, and gcc and g++ from one conda-forge install. Python packages are pinned in
  `uv.lock`. The README says how to install them.
- **The F´ build refuses any other compiler.** `fsw/fprime/CMakeLists.txt` reads the gcc pin from
  `mise.toml` and stops the configure unless both compilers are conda-forge's gcc at that version.
- **F´ and Eigen** are fetched by git tag into gitignored folders: F´'s tag is in
  `fsw/fprime/fprime-tag`, Eigen's in `fsw/fprime/CMakeLists.txt`.

## Code standards

The flight C++ follows the standards [ADR 0007 rev 1](decisions/0007-write-the-flight-cpp-to-fprime-s-rules-with-jpl-s-and-a-numeric-tier-from-jsf-and-cert.md) chose, in its order of precedence. The rules from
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
   expression (AV 203), and a cyclomatic complexity of 20 or less per function, a function whose complexity comes from a `switch` with many case labels excepted (AV 3).
4. **From SEI CERT C, which CERT C++ applies to C++:** no integer division or remainder by zero
   (INT33-C), and maths-function domain and pole errors prevented by checking the arguments, such as
   `acos` of a dot product that rounds above 1, and range errors detected (FLP32-C).

Editions: JSF AV C++ 2RDU00001 Rev C, December 2005 (<https://stroustrup.com/JSF-AV-rules.pdf>);
JPL D-60411 v1.0 external edition (<https://yurichev.com/mirrors/C/JPL_Coding_Standard_C.pdf>);
Holzmann, The Power of Ten, IEEE Computer 2006 (<https://spinroot.com/gerard/pdf/P10.pdf>); SEI CERT C
Coding Standard, 2016 Edition, rules
[INT33-C](https://wiki.sei.cmu.edu/confluence/display/c/INT33-C.+Ensure+that+division+and+remainder+operations+do+not+result+in+divide-by-zero+errors)
and
[FLP32-C](https://wiki.sei.cmu.edu/confluence/display/c/FLP32-C.+Prevent+or+detect+domain+and+range+errors+in+math+functions).

**Rules of this repository's own:**

- Eigen in flight code uses fixed-size types only; its run-time-sized types allocate (CPP-1).
- A fixed capacity's comment states the worst case it is sized against and the margin above it, and
  one more than it holds asserts.

## How each rule is held

| Check | Holds |
|---|---|
| F´'s validation set (`-Wall -Wextra -pedantic -Wconversion -Wdouble-promotion -Wshadow -Wold-style-cast`) as errors, over everything compiled | JPL rule 2, no warnings left; AV 180, AV 162 in part |
| `-Wfloat-equal`, `-Wvla`, `-Wduplicated-cond`, `-Wduplicated-branches` and `-Wlogical-op` on every C++ source but F´'s own and its autocoder's `*Ac.cpp` | AV 202; a stack sized at run time, which F´ allows only so its generated ports compile; a condition or branch copied without its edit |
| `-fno-exceptions` and `-fno-rtti` | CPP-25; AV 208 |
| F´'s and Eigen's headers are system headers | The stricter warnings stay off F´'s and Eigen's own code |
| `fsw/fprime/compile_flags_test.py` | Each source is compiled with the flags of its kind, read from the commands ninja runs |
| `lab/allocation_test.py`, and each algorithm's `fprime_test.py` with the `flight_allocations` fixture | No allocation by the flight software after its first step (CPP-1, JPL rule 5, Power of 10 rule 3) |
| Review | Everything else: among it AV 3, INT33-C, FLP32-C and an allocation on a path no test flies |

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
- **A static analyzer for allocation.** None of the free ones separates startup from a step.
- **Locking the allocator after startup and trapping `malloc`.** It replaces the allocator of a
  process Python shares; the test sees the same allocations in the steps it flies.
- **Run-time hardening** (stack protector, fortified libc, control-flow protection). It defends
  against an attacker this process does not have, and costs time in a step.

## Test equipment

The Python bindings that host the flight software (`lab/pins/`, the pybind modules) are test
equipment, not flight code: they may throw, use RTTI and allocate, and their allocations are not
the flight software's.

**An F´ assert raises in Python.** The bindings' assert hook throws a C++ exception, which pybind11
turns into a Python error a test can catch. The exception unwinds through flight frames compiled
with `-fno-exceptions` and runs none of their destructors, as `RaisingAssertHook` in
`lab/pins/FprimePins.cpp` explains. So a deployment that asserted is discarded and a fresh copy
loaded, never used again. Aborting on an assert instead would end the test run and leave no test
able to check that an assert fires; compiling the flight code with exceptions in test builds would
leave the flags not holding the code tested.
