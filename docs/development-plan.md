# Development plan

How the flight software is built and what its C++ is written to. It joins the two documents
DO-178C keeps apart, the development plan's environment (§11.2) and the code standards (§11.8), as
NASA NPR 7150.2 does with SWE-013 and SWE-061. Which standards the C++ follows, and why those, is
[ADR 0007 rev 1](decisions/0007-write-the-flight-cpp-to-fprime-s-rules-and-build-it-with-fprime-s-warnings.md);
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

The flight C++ follows the standards [ADR 0007 rev 1](decisions/0007-write-the-flight-cpp-to-fprime-s-rules-and-build-it-with-fprime-s-warnings.md) chose, in its order of precedence. The rules from
them it is held to:

1. **F´'s C++ rules, CPP-1 to CPP-37**
   (`fsw/fprime/lib/fprime/.github/skills/fprime-cpp-design/SKILL.md`). Among them: no dynamic
   memory after initialization (CPP-1), F´'s own containers and arrays over raw storage (CPP-21,
   CPP-22), no exceptions, RTTI, STL or `std::string` (CPP-25).
2. **The JPL Institutional Coding Standard for C**, where F´'s rules are silent (CPP-27). The Power
   of 10 is within it.
3. **From JSF AV C++, the numeric rules neither has:** no mixing of signed and unsigned (AV 162), no
   implicit conversion that loses information (AV 180), no exact comparison of floating-point values
   (AV 202), no overflow in an expression (AV 203).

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
| Review | Everything else, and an allocation on a path no test flies |

The flags are set in `fsw/fprime/CMakeLists.txt`.

## Test equipment

The Python bindings that host the flight software (`lab/pins/`, the pybind modules) are test
equipment, not flight code: they may throw, use RTTI and allocate, and their allocations are not
the flight software's.

**An F´ assert raises in Python.** The bindings' assert hook throws a C++ exception, which pybind11
turns into a Python error a test can catch. The exception unwinds through flight frames compiled
with `-fno-exceptions`; that works because gcc emits unwind tables by default, and destructors in
those frames do not run. So a deployment that asserted is discarded and a fresh copy loaded, never
used again. Aborting on an assert instead would end the test run and leave no test able to check
that an assert fires; compiling the flight code with exceptions in test builds would leave the flags
not holding the code tested.
