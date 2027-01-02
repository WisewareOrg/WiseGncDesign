# Testing

How this repository's tests are organized and run, against the four tiers the organization's plan names: unit,
integration, contract and system. Which checks run them is in [`CI.md`](CI.md).

## Where tests live

- A Python test sits beside the code it tests, in a file named `*_test.py`. `pyproject.toml`'s `testpaths` are
  `algorithms`, `fsw`, `ground`, `harness`, `lab` and `missions`; a bare `pytest` runs them in parallel (`-n logical`).
  wise-ci's `python` check collects `*_test.py` files only.
- The requirement analyzers in `analysis/test_*.py` are outside `testpaths`, so `just test` never runs them. `just judge`
  runs them over the active Monte Carlo session; they judge flights against the requirements tree, and are described in
  the [README](../README.md#judging).
- `parity.py` and `gross_check.py` in an algorithm's folder are not `*_test.py` files. `wise-ci.toml`'s
  `[tests] test-code` lists them among the files that are run but not delivered.
- There is no C++ test source: a tracked C++ file holds no `TEST`, `TEST_F` or `TEST_P` macro. The flight C++ is
  exercised through its F´ extension by pytest tests: each algorithm's `fprime_test.py`, `lab/*_test.py`,
  `ground/fprime_station_test.py` and the tests beside each F´ component under `fsw/fprime/`.
- `conftest.py` at the root holds the fixtures every package's tests share: an F´ copy, its station, a drain, messages
  and parameters. A test that reaches the F´ build takes the `fprime_configuration` fixture, which skips a
  configuration the F´ build does not build, and skips altogether when the build or its dictionary is absent.
- `fsw/mock/` is a mock contract, a mock GNC sub-topology and a mock component, which tests fly through the
  `contract` argument.

## Monte Carlo tests

A mission's test flies each configuration, build and scenario as a Monte Carlo test. It flies two cases, into the
reserved `scratch` session, unless `--full-monte-carlo` is passed; bare `pytest`, `just test` and CI do not pass it,
and `just fly` and the `%%monte_carlo` cell do. The [README](../README.md#sessions-and-flying) has the commands.

## The tiers here

| Tier | What this repository places in it |
|---|---|
| system | The files `wise-ci.toml`'s `[tests] system` names: `algorithms/imu_dead_reckoning/notebooks_test.py`, `algorithms/wheel_spinner/notebooks_test.py` and `missions/missions_test.py`. They run the notebooks end to end, with their Monte Carlo and parity runs, apart from the other tests and unmeasured |
| unit, integration, contract | The repository does not state which of its other test files belong to which of these tiers |

## When each test runs

| When | Job | What runs |
|---|---|---|
| A pull request, and a push to `main` | `pytest` (`checks.yml`) | Every test in `testpaths`, the system files included, with the F´ deployment built in `Release` |
| A pull request, and a push to `main` | `python-first` (`checks.yml`) | The same, with no F´ build: the F´ tests skip |
| A pull request, a push to `main`, a merge group, and Mondays at 06:00 UTC | `wise-ci` (`wise-ci.yml`), `python` check | The `*_test.py` files under coverage; the `[tests] system` files apart, unmeasured |
| The same | `wise-ci`, `cpp` check | `just cpp-test`: the F´ build in `Debug`, every test but the `[tests] system` files and the build-flags test, under the sanitizers and with coverage; then a plain `Release` build, which the `python` check's run tests |
| A pull request, and a push to `main` | `code-standard` (`checks.yml`) | No test: CodeQL over the build, judged by `fsw/fprime/code_standard.py`, whose own tests are in `[tests] test-code` |

`[tests] test-code` also lists the Monte Carlo machinery's, the Doorstop item validator's, the stub generators' and the
toolchain hook's tests, and the `harness`, `scenarios` and `missions` folders, as files that are run but not delivered.

What runs before a release is not stated here: the repository states no release procedure.

## Running tests locally

```sh
just test                                 # every test in testpaths; every Monte Carlo capped at two cases
uv run --no-sync pytest path/to/file.py   # one file
just fly missions/dead_reckoner_leo.py    # a notebook's full flight, into the active session
just cpp-test                             # the run wise-ci's cpp check measures
```

`just test` builds the F´ extension first, so an edit to C++ or FPP is picked up. The environment is set up as the
[README](../README.md#development) says.
