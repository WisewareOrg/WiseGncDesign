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
        (cd fsw/fprime && uv run --no-sync fprime-util generate --force -DCMAKE_BUILD_TYPE=Release -DPython_EXECUTABLE="$(uv run --no-sync python -c 'import sys; print(sys.executable)')")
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

# Check the Doorstop requirements tree with wise-ci's check-reqs.
reqs:
    uv run --locked --project docs/requirements check-reqs --root docs/requirements

# Fly a notebook's Monte Carlo tests headless at full count into the active session; extra arguments go to pytest.
fly notebook *args: fsw
    uv run --no-sync pytest {{notebook}} --full-monte-carlo {{args}}

# Run wise-ci's check-python, as CI does, on a fresh F´ build, whose stubs ty reads.
python: fsw
    uv run --locked check-python

# Time both parity notebooks' capped flights per build, and their collection alone, here and in `other`.
bench other="" runs="5": fsw
    hyperfine --warmup 1 --runs {{runs}} --export-markdown monte_carlo/bench.md \
      -L tree "{{justfile_directory()}}{{ if other == "" { "" } else { "," + other } }}" \
      -L mode "-k fprime,-k python,--collect-only" \
      'uv run --no-sync --directory {tree} pytest algorithms/imu_dead_reckoning/parity.py algorithms/wheel_spinner/parity.py -n 0 -q {mode}'
