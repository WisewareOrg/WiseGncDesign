# WiseGncDesign

WiseGncDesign holds Wiseware's GNC flight software in two builds side by side, Python and F´ (C++),
flown against simulated spacecraft from [WiseDynamics](https://github.com/WisewareOrg/WiseDynamics),
which `pyproject.toml` pins under `[tool.uv.sources]`. The flight software runs at 1 Hz, and the
simulation steps its dynamics and samples the IMU at the flight software's period at every fidelity.

The repository's parts are laid out under Development.

## Development

### Layout

```text
harness/       mission.py, requirements_tree.py, judging.py (a pytest plugin),
               notebook.py, runs.py, parity.py
analysis/      one analyzer per metric: its limits, error math and plot
scenarios/     how each scenario a TST item references is flown: its ground procedure and marks
algorithms/<name>/   notebook, its F´ component, gross check, tests, and an __init__
                                    re-exporting the notebook
algorithms/utils/    the math the algorithms share, a folder per utility; one with C++ for the
                     F´ build has a pybind11 extension `just fsw` builds, for its tests
missions/      notebooks that plan missions, and the test running them
fsw/           the flight software: python/, the Python build's partitions; fprime/, the F´
               project; fpp/, the shared FPP contract and GNC sub-topologies; and a worked example
ground/        the ground: dictionary, radio edge, F´ ground station and procedures
lab/           the lab adapter hosting each configuration's F´ build in the simulation, and its
               pybind11 module
docs/          requirements/ (Doorstop tree), decisions/ (ADRs), development-plan.md
```

Tests sit beside the code they test. The suite needs the simulator installed, from `just pinned`
(the WiseDynamics commit in `uv.lock`) or `just local` (an editable checkout at
`$WISE_DYNAMICS_PATH`, default `../WiseDynamics`). The tools are the versions `mise.toml`
pins, and Python the version `.python-version` pins, which uv installs: run `mise install` once,
with mise activated or its shims on `PATH`, then `just pinned` or `just local`, which replaces a
`.venv` built on another Python.

### The F´ build

`just pinned` and `just local` also build the F´ deployment. The toolchain and the compiler check
are in [`docs/development-plan.md`](docs/development-plan.md#development-environment), which also
says where F´ and Eigen are fetched; the build also needs git. Fetching them needs network access
to GitHub and GitLab only the first time, or when a tag changes. A lock check or sync also needs
GitHub whenever uv rebuilds the F´ toolchain's metadata: with a fresh uv cache or a changed tag.
Each sync rebuilds the F´ build cache from scratch, which needs no network. The build also writes
the gitignored type stubs ty reads. The lock takes the F´ toolchain's versions from the
`requirements.txt` at the F´ tag over the network. Why by tag, and why one pin, is in
[ADR 0003 rev 4](docs/decisions/0003-fly-the-fprime-flight-software-inside-the-basilisk-process.md).

Test runs queue on one lock through `.claude/hooks/guard-tests.sh`. A queued run that gives up exits 75
with the reason; retry it, never work around the lock.

`just test`, `just fly` and `just lab` rebuild the F´ extension first, so an edit to C++ or FPP is
picked up. That rebuild reuses the existing cache, so after switching branches run `just pinned` or
`just local` to rebuild it from scratch. A process cannot reload the extension, so a notebook
kernel that loaded it refuses to fly once it is rebuilt; restart the kernel. A Python build needs
no F´ build, and the F´ build's tests skip when it is absent; where a Python build's dictionary
comes from is in [`fsw/README.md`](fsw/README.md#the-dictionary). Why the F´ build flies inside
the simulation is in
[ADR 0003 rev 4](docs/decisions/0003-fly-the-fprime-flight-software-inside-the-basilisk-process.md),
and how it meets the sim in
[ADR 0006 rev 1](docs/decisions/0006-meet-the-sim-as-a-hardware-in-the-loop-rig-on-bus-bytes.md);
how it is commanded, how its telemetry is recorded and where the dictionary comes from are in
[ADR 0004 rev 3](docs/decisions/0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md).

Generated code is never committed. Only hand-written sources are tracked: FPP, `.in` templates,
CMake, Python, C++ and docs. Anything rendered or generated (rendered templates, F´ autocoder
output, generated converters, dictionaries, built extensions, type stubs) is produced at build or
import time into a build or temp directory and stays untracked. A Python build's dictionary is one
case, generated into a temp dir as ADR 0004 rev 3 records.

### Requirements and missions

`docs/requirements/` is a Doorstop tree. SYS items are capabilities, and SRS items are the rungs
under them: a performance rung carries `x`, `p` and `c` as attributes and is judged over flights in
the scenarios, the TST items, linked to it; a binary rung carries none, is met or not, and its TST
item is a test case referencing the automated tests that verify it. Its items and values, apart from
those of the telemetry and event downlinks, of event recording and of commanding, are placeholders for exercising
the tooling. wise-ci's `reqs` check holds that every item and link is reviewed and that no file a TST references has changed
since. A TST item whose tests are not yet written is pending: `active: false`, its header prefixed `Pending: `, and its
text the accepted test case; the change that adds its tests activates it, drops the prefix and gives it its
`references`.

A mission is a value in a notebook: `Mission(vehicle=…, gnc=…, build=…, scenarios=…)`, with
optional `rungs=…` and `check=…`. `gnc` names a configuration, a GNC sub-topology in
`fsw/fpp/gnc/`, and `build` is `"python"` or `"fprime"`. Each algorithm component claims its
capabilities with `@ provides: SYS...` lines in its `.fpp`, the configuration claims their union,
and a flight is judged on the rungs its scenario links to that sit under those capabilities. The
ground writes each case's parameters, from each algorithm notebook's `parameters(scenario, vehicle)`, as a
record beside its run file, and the harness builds the configuration's build on it.
`mission_tests` turns missions into Monte Carlo tests: a class per vehicle holding a test per
configuration, build and scenario, such as `test_ImuDeadReckoning_python_leo500`. A flight's end
belongs to its scenario, never to a fixed length: the simulator stops only on time, so the one
stopping rule the harness binds is the TST definition's duration. The reasoning is in
[ADR 0002 rev 2](docs/decisions/0002-fly-missions-from-notebooks-against-a-requirements-tree.md).

### Notebooks

An algorithm notebook, `algorithms/<name>/<name>.py`, holds the algorithm's derivation and
implementation, then its mission, then cells that run in the notebook only and judge and plot. An
algorithm with an F´ build also has `parity.py` beside it, which flies both builds and holds them to
parity case by case with `harness/parity.py`. A mission notebook in `missions/` plans missions
instead, such as one algorithm on several vehicles. Each is a jupytext percent-format `.py`, the
source of truth, paired with an `.ipynb` beside it that git ignores. The `.py` records no kernel;
the `.ipynb` keeps the kernel chosen on the machine, and a headless run uses the registered
`wise-gnc-design` kernel.

To work in a notebook, run `just pinned` or `just local`, which sync the environment, register the
kernel and create the `.ipynb` files, then `just lab` and open the `.ipynb` on the `WiseGncDesign`
kernel. Pick a session first, run the `%%monte_carlo` cell to fly the mission, then call `judge()`
for the matrix and `plots("<SRS ID>")` for a rung's plots.

### Sessions and flying

Monte Carlo tests refuse to run without an active session, a named folder under `monte_carlo/`.
`just session <name>` makes `<name>` active, and `just session` with no name lists the sessions.
Each flight's runs land under the session in a folder of its own, so several vehicles and notebooks
share one session.

A Monte Carlo test flies two cases, into the reserved `scratch` session, unless `--full-monte-carlo`
is passed. The `%%monte_carlo` cell and `just fly` pass it; bare `pytest`, the VS Code test explorer,
`just test` and CI do not.

```sh
just session <name>
just fly missions/dead_reckoner_leo.py          # a notebook's full flight, into the active session
uv run --no-sync pytest missions/dead_reckoner_leo.py --full-monte-carlo   # the same, spelled out
```

### Judging

`just judge` runs the requirement analyzers in `analysis/`, outside `testpaths` so `just test` never
judges, over the active session. `judge()` in a notebook does the same and returns the matrix, a row
per rung and a column per flight. A failing rung lists each failing case with the command that
re-simulates it. The report lands in the session's `report/` and is rebuilt on every judging; start
at `report/matrix.md`. How a verdict is reached is in
[ADR 0002 rev 2](docs/decisions/0002-fly-missions-from-notebooks-against-a-requirements-tree.md) and
[ADR 0001 rev 2](docs/decisions/0001-judge-monte-carlo-sessions-with-requirement-analyzers.md).

### Recipes and CI

How to take part is the [organization contributing guide](https://github.com/WisewareOrg/.github/blob/main/CONTRIBUTING.md).

`just --list` shows every recipe with its description. `.github/workflows/wise-ci.yml` runs every
shared check through the one entry, `uv run --locked wise-ci` (`just check` runs it locally), pinned by
commit in `pyproject.toml`; each check's behaviour, and the keys of `wise-ci.toml`, are in
[wise-ci's README](https://github.com/WisewareOrg/wise-ci/blob/e109e4be4ada03aa465c8468f5800b66becd4117/README.md).
Its C and C++ check runs `just cpp-test` twice, under the sanitizers in a fresh checkout and with coverage in the tree:
the F´ build and the unit, integration and contract tests, which writes the type stubs its Python check reads; the
notebooks' Monte Carlo and parity runs are not part of it. The same command builds its C and C++ CodeQL analysis.
Both runs build the deployment unoptimised, as CMake's `Debug`, so gcov counts the lines and branches the source has
rather than what `-O3` made of them; the command then rebuilds it plain as `Release`, the build `just fsw` makes
everywhere else, which the later checks read and the CodeQL analysis reads beside the `Debug` one. The warnings of
`-Wall` that need optimisation (`-Warray-bounds`, `-Wmaybe-uninitialized`) fire only in the `Release` build, where F´'s
validation set makes them errors.
Its Python check measures every test but those runs, the system tier `wise-ci.toml` states, which it
runs apart, unmeasured. `.github/workflows/checks.yml` holds what the entry does not run: the suite, the Python path with no
F´ build, and `code-standard` (CodeQL over the flight C++, judged against
[`docs/development-plan.md`](docs/development-plan.md)).
