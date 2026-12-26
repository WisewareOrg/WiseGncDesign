# The F´ release the framework clone and the lock's F´ toolchain pins are fixed by.
fprime_tag := trim(read("fsw/fprime/fprime-tag"))

# Sync the sim, notebook and F´ groups at their locked versions, register the kernel and build the F´ deployment from scratch.
_sync: _environment
    rm -f fsw/fprime/build-fprime-automatic-native/CMakeCache.txt
    just fsw

# Clone F´ at its tag, sync the sim, notebook and F´ groups at their locked versions and register the kernel.
_environment:
    #!/usr/bin/env bash
    set -euo pipefail
    clone=fsw/fprime/lib/fprime
    if [ "$(git -C "$clone" describe --tags --exact-match 2>/dev/null || true)" != "{{fprime_tag}}" ]; then
        rm -rf "$clone"
        git clone --quiet --depth 1 --branch "{{fprime_tag}}" https://github.com/nasa/fprime "$clone"
    fi
    uv sync --locked
    uv run --no-sync python -m ipykernel install --sys-prefix --name wise-gnc-design --display-name "WiseGncDesign"

# Build each configuration's F´ deployment into lab: its Python extension and its dictionary, and the type stubs ty reads; `build_type` is CMake's.
fsw build_type="Release":
    #!/usr/bin/env bash
    set -euo pipefail
    build=fsw/fprime/build-fprime-automatic-native
    # C and C++ from mise.toml's `conda:gxx`.
    gxx_bin="$(mise where conda:gxx)/bin"
    export CC="$gxx_bin/gcc" CXX="$gxx_bin/g++"
    if [ ! -f "$build/CMakeCache.txt" ]; then
        (cd fsw/fprime && uv run --no-sync fprime-util generate --force -DCMAKE_BUILD_TYPE={{build_type}} -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DPython_EXECUTABLE="$(uv run --no-sync python -c 'import sys; print(sys.executable)')")
    elif ! grep -qxE 'CMAKE_BUILD_TYPE:[A-Z]+={{build_type}}' "$build/CMakeCache.txt"; then
        # In place: `generate --force` would purge the tree and the coverage notes gcovr reads.
        uv run --no-sync cmake -DCMAKE_BUILD_TYPE={{build_type}} "$build"
    fi
    # F´ reruns its version command only when its outputs are missing, so remove them to restamp.
    rm -f "$build"/versions/version.{hpp,cpp,json}
    uv run --no-sync cmake --build "$build" --target _wise_fsw

# Install an editable WiseDynamics checkout and print the one in use.
local: _sync
    uv pip install -e "${WISE_DYNAMICS_PATH:-../WiseDynamics}[notebook]"
    uv run --no-sync python -c "import wise_dynamics; print(wise_dynamics.__file__)"
    uv run --no-sync jupytext --sync $(grep -l '^#   jupytext:' algorithms/*/*.py missions/*.py)

# Install the WiseDynamics commit in uv.lock and print the one in use.
pinned: _sync
    uv run --no-sync python -c "import wise_dynamics; print(wise_dynamics.__file__)"
    uv run --no-sync jupytext --sync $(grep -l '^#   jupytext:' algorithms/*/*.py missions/*.py)

# Open JupyterLab in this environment.
lab: fsw
    uv run --no-sync python -c "import wise_dynamics; print(wise_dynamics.__file__)"
    uv run --no-sync jupyter lab

# Run the test suite: every Monte Carlo capped at two cases, the notebooks run end to end.
test *args: fsw
    uv run --no-sync pytest {{args}}

# Make `name` the active Monte Carlo session; with no name, list the sessions.
session name="":
    uv run --no-sync pytest --sim-session {{name}}

# Judge the active session against the requirement analyzers.
judge *args:
    uv run --no-sync pytest analysis {{args}}

# Fly a notebook's Monte Carlo tests headless at full count into the active session; extra arguments go to pytest.
fly notebook *args: fsw
    uv run --no-sync pytest {{notebook}} --full-monte-carlo {{args}}

# Run every wise-ci check, as CI does; its C and C++ check builds F´ first, which writes the stubs its Python check reads.
check:
    uv run --locked wise-ci

# wise-ci's `[cpp] test`: the F´ build as `Debug`, the tests but the `[tests] system` files, then the plain `Release` build.
cpp-test:
    #!/usr/bin/env bash
    set -euo pipefail
    # The sanitizer runtimes reach the tests and the build's stub steps (WISE_PRELOAD), not the sync or the compiler.
    preload="${LD_PRELOAD-}"
    unset LD_PRELOAD
    export WISE_PRELOAD="$preload"
    # The sync's source builds (crcmod, WiseDynamics) take no sanitizer flags: an uninstrumented interpreter aborts on them.
    env -u CFLAGS -u CXXFLAGS -u LDFLAGS just _environment
    rm -f fsw/fprime/build-fprime-automatic-native/CMakeCache.txt
    # -O0: gcov counts the source's own lines and branches.
    just fsw Debug
    listed="$(uv run --no-sync python -c 'import tomllib; print(*tomllib.load(open("wise-ci.toml", "rb"))["tests"]["system"], sep="\n")')"
    mapfile -t system <<<"$listed"
    # compile_flags_test reads compile commands the environment's flags make alike; it runs against the plain build.
    LD_PRELOAD="$preload" uv run --no-sync pytest "${system[@]/#/--ignore=}" \
        --deselect fsw/fprime/compile_flags_test.py::test_every_source_of_the_build_is_compiled_with_the_flags_of_its_kind
    # An instrumented extension aborts in an uninstrumented interpreter, so the later checks get the plain build; the
    # instrumented objects' coverage notes stay beside them for gcovr.
    build=fsw/fprime/build-fprime-automatic-native
    uv run --no-sync cmake -DCMAKE_C_FLAGS= -DCMAKE_CXX_FLAGS= -DCMAKE_EXE_LINKER_FLAGS= \
        -DCMAKE_SHARED_LINKER_FLAGS= -DCMAKE_MODULE_LINKER_FLAGS= "$build"
    just fsw
