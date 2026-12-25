# The F´ release the framework clone and the lock's F´ toolchain pins are fixed by.
fprime_tag := trim(read("fsw/fprime/fprime-tag"))

# Sync the sim, notebook and F´ groups at their locked versions, register the kernel and build the F´ deployment from scratch.
_sync:
    #!/usr/bin/env bash
    set -euo pipefail
    clone=fsw/fprime/lib/fprime
    if [ "$(git -C "$clone" describe --tags --exact-match 2>/dev/null || true)" != "{{fprime_tag}}" ]; then
        rm -rf "$clone"
        git clone --quiet --depth 1 --branch "{{fprime_tag}}" https://github.com/nasa/fprime "$clone"
    fi
    uv sync --locked --group sim --group notebooks --group fprime
    uv run --no-sync python -m ipykernel install --sys-prefix --name wise-gnc-design --display-name "WiseGncDesign"
    rm -f fsw/fprime/build-fprime-automatic-native/CMakeCache.txt
    just fsw

# Build each configuration's F´ deployment into lab: its Python extension and its dictionary, and the type stubs ty reads.
fsw:
    #!/usr/bin/env bash
    set -euo pipefail
    build=fsw/fprime/build-fprime-automatic-native
    # C and C++ from mise.toml's `conda:gxx`.
    gxx_bin="$(mise where conda:gxx)/bin"
    export CC="$gxx_bin/gcc" CXX="$gxx_bin/g++"
    if [ ! -f "$build/CMakeCache.txt" ]; then
        (cd fsw/fprime && uv run --no-sync fprime-util generate --force -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DPython_EXECUTABLE="$(uv run --no-sync python -c 'import sys; print(sys.executable)')")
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

# The tests wise-ci's C and C++ check builds and measures under the sanitizers and coverage: the F´ build and the unit, integration and contract tests, never the notebooks' Monte Carlo and parity runs.
cpp-test:
    #!/usr/bin/env bash
    set -euo pipefail
    # The sanitizer runtimes are preloaded for the tests, where the instrumented extension loads into an uninstrumented
    # interpreter; the sync and the build run without them.
    preload="${LD_PRELOAD-}"
    unset LD_PRELOAD
    # The build's stub steps import the extension they stub, so they take the preload from here.
    export WISE_PRELOAD="$preload"
    just _sync
    # compile_flags_test reads the build's compile commands, which the measured run's environment flags give every
    # source alike; it runs against the plain build in wise-ci's Python check and in the pytest job.
    LD_PRELOAD="$preload" uv run --no-sync pytest -k "not runs_end_to_end" \
        --deselect fsw/fprime/compile_flags_test.py::test_every_source_of_the_build_is_compiled_with_the_flags_of_its_kind \
        2>&1 | tee /tmp/diag-measured.log
    echo "DIAG: symbolize"
    grep -oE '_power_cycle_[0-9]+\._wise_fsw_[A-Za-z]+\.cpython[^+]*\+0x[0-9a-f]+' /tmp/diag-measured.log | sort -u \
        | while IFS= read -r hit; do
            lib="lab/${hit#*.}"; lib="${lib%%+*}"; off="${hit##*+}"
            echo "DIAG: $lib $off"
            addr2line -f -C -i -e "$lib" "$off" || true
            nm -C -n --defined-only "$lib" | python3 -c 'import sys; o=int(sys.argv[1],16); l=[x for x in sys.stdin if x[:1].isalnum() and int(x.split()[0],16)<=o]; print("DIAG nm:", l[-1].rstrip() if l else None)' "$off" || true
        done
    echo "DIAG: gcda count $(find fsw/fprime/build-fprime-automatic-native -name '*.gcda' | wc -l)"
    # The later checks import the extensions in an uninstrumented interpreter, which an instrumented build aborts, so the
    # build is redone plain; the instrumented objects' coverage notes stay beside them for gcovr.
    build=fsw/fprime/build-fprime-automatic-native
    uv run --no-sync cmake -DCMAKE_C_FLAGS= -DCMAKE_CXX_FLAGS= -DCMAKE_EXE_LINKER_FLAGS= \
        -DCMAKE_SHARED_LINKER_FLAGS= -DCMAKE_MODULE_LINKER_FLAGS= "$build"
    uv run --no-sync cmake --build "$build" --target _wise_fsw
    echo "DIAG: python worker"
    mkdir -p /tmp/diag-cov /tmp/diag-cov2 /tmp/diag-cov3
    rc=$(uv run --no-sync python -c 'import wise_ci.python, pathlib; print(pathlib.Path(wise_ci.python.__file__).parent / "coverage.toml")')
    for lib in lab/_wise_fsw_*.so algorithms/utils/*/_*.so; do echo "DIAG ldd $lib"; ldd "$lib" | grep -i -E 'asan|ubsan|not found' || true; done
    env | grep -E '^(LD_|ASAN|UBSAN|CFLAGS|CXXFLAGS|LDFLAGS|COVERAGE|PYTHON)' || true
    COVERAGE_FILE=/tmp/diag-cov/data timeout 300 uv run --locked coverage run --rcfile="$rc" --source=. -m pytest \
        -o python_files='*_test.py' -s -p no:cacheprovider -n 2 --collect-only -q 2>&1 | tail -60 || true
    COVERAGE_FILE=/tmp/diag-cov2/data timeout 300 uv run --locked coverage run --rcfile="$rc" --source=. -m pytest \
        -o python_files='*_test.py' -s -p no:cacheprovider -n 0 --collect-only -q 2>&1 | tail -15 || true
    COVERAGE_FILE=/tmp/diag-cov3/data timeout 300 uv run --locked coverage run --rcfile="$rc" --source=. -m pytest \
        -o python_files='*_test.py' -s -p no:cacheprovider -n 2 -x fsw/payloads_test.py lab/power_cycle_test.py 2>&1 \
        | tail -60 || true
    timeout 300 uv run --locked pytest -o python_files='*_test.py' -s -p no:cacheprovider -n 2 --collect-only -q 2>&1 \
        | tail -15 || true
