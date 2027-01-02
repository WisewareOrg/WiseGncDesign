# Continuous integration

Each check this repository runs, what it enforces, and how to run it. The shared checks' own behaviour, rulings and
limits are in wise-ci, at the commit `pyproject.toml` pins under `[tool.uv.sources]`; this document says which run
here and what this repository adds. What each test tier covers, and when its tests run, is in
[`TESTING.md`](TESTING.md).

## Where the checks run

| Workflow | Runs on | Jobs |
|---|---|---|
| `.github/workflows/wise-ci.yml` | a pull request, a push to `main`, a merge group, and Mondays at 06:00 UTC | `wise-ci`, `codeql-matrix`, `codeql-analysis`, `codeql upload` |
| `.github/workflows/checks.yml` | a pull request and a push to `main` | `pytest`, `python-first`, `code-standard` |

A superseded pull-request run is cancelled; a run for any other trigger is not. Every third-party action is pinned by
commit, and both workflows' tools are installed by `jdx/mise-action` from `mise.toml`.

## The shared checks: the `wise-ci` job

The `wise-ci` job runs `uv run --locked wise-ci`, which runs every check below and prints a verdict for each; it fails
when a check fails or is not judged. A check with nothing of its kind to judge reports so and does not fail.
[wise-ci's README](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/README.md) says how a check is written and run, and each check's own README, under
`wise_ci/<check>/`, says what it decides.

| Check | Enforces | What it judges here |
|---|---|---|
| [`python`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/python/README.md) | The organization's Python standard: ruff, docstrings, the tests under coverage, `ty`, the lock, `pip-audit`, line length and UTF-8 | Every tracked `.py` file; the tests it runs are the `*_test.py` files, with `[tests] system` run apart |
| [`cpp`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/cpp/README.md) | The organization's C and C++ standard: formatting, the measured run of `[cpp] test` under the sanitizers with gcovr, doxygen, cppcheck, clang-tidy, vulnerability scan of the tree | The tracked C++ and FPP; `[cpp]` in `wise-ci.toml` names the build, the test command and the flight code |
| [`reqs`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/reqs/README.md) | The Doorstop tree: every item and link reviewed, no suspect link, headers and citations, no file a TST item references changed since its review | `docs/requirements/` and every citation of it |
| [`adrs`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/adrs/README.md) | `docs/decisions/` and its index agree; every citation of an ADR pins its current revision; no ADR is more than one revision past `main`'s | `docs/decisions/` |
| [`docs_index`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/docs_index/README.md) | Every tracked Markdown file has a row in `docs/README.md` and every row names one | The whole tree |
| [`eol`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/eol/README.md) | No CRLF line ending in a text file | The whole tree |
| [`secret_scan`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/secret_scan/README.md) | gitleaks over every commit | The full history, which the job checks out |
| [`workflow_audit`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/workflow_audit/README.md) | zizmor and actionlint | `.github/workflows/` |
| [`branch`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/branch/README.md) | The branch name, its open issue, label, milestone and parent, and the Development link (PROC-001, PROC-003 to PROC-008, PROC-010) | A pull request only |
| [`pr_title`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/pr_title/README.md) | The pull-request title is a Conventional Commit (PROC-009) | A pull request only |
| [`repo_floor`](https://github.com/WisewareOrg/wise-ci/blob/43fae3d2e7f5391f6c0b2df1d1bfdf706c8e1217/wise_ci/repo_floor/README.md) | The repository's rulesets and settings meet the organization's floor, and it carries no contributing guide of its own (PROC-011 to PROC-014, PROC-020) | The repository's live settings |
| `go`, `shell`, `typescript`, `arch` | Their language's standard; the architecture model | No tracked `.go`, `.sh`, `.ts` or `.svelte` file, and none under `docs/architecture/model/`: nothing to judge |

`wise-ci.toml` is this repository's one file of settings for the shared checks:

- `[cpp] test` is `just cpp-test`, and `[cpp] compile-commands` and `[cpp] flight` name the F´ build's compile
  database and the flight C++ folders.
- `[tests] system` names the system-tier test files, which the `python` and `cpp` checks leave out of their measured
  runs; `[tests] test-code` names files that are run but are not product code.
- `[[advisory]]` records the one dependency advisory the repository does not fix, with its reason.

### CodeQL

The `codeql-matrix` job prints the languages to analyze, `codeql-analysis` analyses each (the C and C++ leg is built by
`[cpp] test`'s command, through `wise-ci --codeql-build`), and `codeql upload` uploads each result to code scanning. A
A built leg's alerts are filtered to tracked files before upload. The `process-gates` ruleset carries a
`code_scanning` rule over CodeQL, so an open alert blocks a merge.

## The repository's own checks: `checks.yml`

| Job | What it runs | What it enforces |
|---|---|---|
| `pytest` | `just _sync` (every dependency group, the kernel, the F´ deployment built from scratch), then a step that imports every configuration's extension and its dictionary and each C++ utility's extension, then `uv run --no-sync pytest`, then `git status --porcelain` | The suite passes with the F´ build present; a build that leaves an extension out fails; what the build and the suite write is gitignored |
| `python-first` | `uv sync --locked`, the kernel, a clone of F´ at `fsw/fprime/fprime-tag`, `uv run --no-sync pytest`, and the same `git status` test | The Python path flies with no F´ build; the F´ build's tests skip |
| `code-standard` | A CodeQL database of the F´ sync and build, analysed with `fsw/fprime/code_standard.qls`, then three steps of `fsw/fprime/code_standard.py` | The flight C++ against `docs/development-plan.md`: `findings` (the alerts), `plan` (the queries the document names and the queries the run executes agree) and `coverage` (what the database holds of the flight sources) |

The three `code_standard.py` steps each run after any earlier failure, so each verdict is read on its own.

## What a merge requires

The repository's rulesets, as `repo_floor` holds them to the organization's floor
([`repository-floor.yml`](https://github.com/WisewareOrg/.github/blob/main/repository-floor.yml)):

| Ruleset | Requires |
|---|---|
| `process-gates` | the `wise-ci` check, and no open code-scanning alert from CodeQL at any threshold |
| `checks` | the `pytest`, `python-first` and `code-standard` checks |
| `pull-request` | a pull request for changes to `main`, which cannot be deleted or force-pushed; the approving-review count it requires is 0 |

## Running a check locally

```sh
just check                              # every shared check: uv run --locked wise-ci
uv run --locked wise-ci python reqs     # only the named checks
just test                               # the suite, with the F´ extension rebuilt first
just cpp-test                           # what [cpp] test runs: Debug build, tests, closing Release build
```

`branch`, `pr_title` and `repo_floor` read GitHub and need a pull request's event or a token; `pr_title` runs only in
CI. The `code-standard` job's steps run where the mise toolchain, with its CodeQL bundle, is installed, with the
commands in `checks.yml`. `just --list` shows every recipe. The environment is set up as the
[README](../README.md#development) says.
