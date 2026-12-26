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
    uv sync --locked --group sim --group notebooks --group fprime
    uv run --no-sync python -m ipykernel install --sys-prefix --name wise-gnc-design --display-name "WiseGncDesign"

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
    # The packages the sync builds from source, crcmod's and WiseDynamics' extensions, take no sanitizer flags, which
    # would make every later uninstrumented interpreter that imports them abort; the F´ build takes them.
    env -u CFLAGS -u CXXFLAGS -u LDFLAGS just _environment
    rm -f fsw/fprime/build-fprime-automatic-native/CMakeCache.txt
    just fsw
    # A test whose child ends by F´'s fatal route, raise(SIGABRT), keeps the child's coverage counts through the helper
    # fsw/fprime/testing/dump_coverage_on_abort.c, preloaded after the sanitizer runtimes; the loader skips a missing
    # preload with a warning, so its absence stops the run here rather than reading as unreached code.
    build=fsw/fprime/build-fprime-automatic-native
    uv run --no-sync cmake --build "$build" --target wise_dump_coverage_on_abort
    helper="$PWD/$build/testing/libdump_coverage_on_abort.so"
    if [[ ! -f $helper ]]; then
        echo "cpp-test: the coverage helper $helper was not built" >&2
        exit 1
    fi
    preload="${preload:+$preload:}$helper"
    # compile_flags_test reads the build's compile commands, which the measured run's environment flags give every
    # source alike; it runs against the plain build in wise-ci's Python check and in the pytest job.
    LD_PRELOAD="$preload" uv run --no-sync pytest -k "not runs_end_to_end" \
        --deselect fsw/fprime/compile_flags_test.py::test_every_source_of_the_build_is_compiled_with_the_flags_of_its_kind
    # DIAGNOSTIC, temporary: gcovr's untaken branches per line in the coverage run, with wise-ci's settings.
    if [[ ${CXXFLAGS-} == *--coverage* ]]; then
        gcov="$(dirname "$(g++ -print-prog-name=cc1plus)")/../../../../bin/gcov"
        where='import pathlib, wise_ci.cpp; print(pathlib.Path(wise_ci.cpp.__file__).parent / "gcovr.cfg")'
        config=$(uv run --no-sync python -c "$where")
        report=$(mktemp)
        script=$(mktemp)
        cat > "$script" <<'PY'
    import collections, json, sys
    for f in json.load(open(sys.argv[1]))["files"]:
        src = open(f["file"]).read().splitlines()
        per = collections.Counter()
        for line in f["lines"]:
            per[line["line_number"]] += sum(1 for b in line.get("branches", []) if b["count"] == 0)
        print(f"## {f['file']}: {sum(per.values())} untaken")
        for n in sorted(per):
            if per[n]:
                print(f"{n:5d} {per[n]:3d}  {src[n - 1].strip()[:100]}")
    PY
        gcovr --config "$config" --gcov-executable "$gcov" --fail-under-line 0 --fail-under-branch 0 \
            --exclude '(?i)(.*[/._-])?(mocks?|tests?|testing|fixtures?)([/._-]|$)' \
            --filter '^(algorithms/[^/]+|algorithms/utils/rk4|fsw/fprime/(cdh|platform|rio)|lab/pins)/[^/]+[.](cpp|hpp)$' \
            --txt-metric branch --txt - --json "$report" || true
        uv run --no-sync python "$script" "$report" || true
    fi
    # The later checks import the extensions in an uninstrumented interpreter, which an instrumented build aborts, so the
    # build is redone plain; the instrumented objects' coverage notes stay beside them for gcovr.
    uv run --no-sync cmake -DCMAKE_C_FLAGS= -DCMAKE_CXX_FLAGS= -DCMAKE_EXE_LINKER_FLAGS= \
        -DCMAKE_SHARED_LINKER_FLAGS= -DCMAKE_MODULE_LINKER_FLAGS= "$build"
    uv run --no-sync cmake --build "$build" --target _wise_fsw
