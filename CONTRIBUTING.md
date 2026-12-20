# Contributing to WiseGncDesign

WiseGncDesign is public. Tickets, branches, pull-request linkage and pull-request titles follow
[WisewareOrg/.github's PROCESS.md](https://github.com/WisewareOrg/.github/blob/main/PROCESS.md),
not restated here.

## CI checks

Every pull request against the default branch runs `process-gates.yml`:

- `check-branch` — the branch is named `<type>_<number>-<name>` for an open, milestoned issue
  carrying exactly one type label, and the PR's Development field links that issue
  (PROCESS.md PROC-001–PROC-008, PROC-010).
- `pr-title` — the PR title is a Conventional Commits subject (PROC-009).
- `repo-floor` — the repository's rulesets meet [`repository-floor.yml`](https://github.com/WisewareOrg/.github/blob/main/repository-floor.yml)
  (PROC-011).

A PR whose base is not the default branch needs the Development-field link written by hand — see
WiseKiosk's [`link-pr` skill](https://github.com/WisewareOrg/WiseKiosk/blob/main/.claude/skills/link-pr/SKILL.md)
for the GraphQL mutation; `Closes #N` in the body only writes that record on a default-base PR.

`checks.yml` runs:

- the requirements, `check-python` and test jobs;
- `check-adrs`: `docs/decisions/` agrees with its index, and every ADR citation pins the ADR's current
  rev ([`docs/decisions/README.md`](docs/decisions/README.md));
- `code-standard`: CodeQL over the flight C++, judged against
  [`docs/development-plan.md`](docs/development-plan.md).

See the [README's Recipes and CI section](README.md#recipes-and-ci).

## Generated code

**Generated code is never committed.** Only hand-written sources are tracked: FPP, `.in`
templates, CMake, Python, C++ and docs. Anything rendered or generated (rendered templates, F´
autocoder output, generated converters, dictionaries, built extensions, type stubs) is produced at build or
import time into a build or temp directory and stays untracked. A Python build's dictionary is one
case, generated into a temp dir as
[ADR 0004 rev 3](docs/decisions/0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md)
records.

## Running tests beside other sessions

Several Claude Code sessions and agents may share a checkout. `.claude/settings.json` registers
[`.claude/hooks/guard-tests.sh`](.claude/hooks/guard-tests.sh), which queues test runs on one lock
so one runs at a time on the machine; its header says what counts as a test run and how the wait
works. A queued run starts by itself when the lock frees; one that gives up exits 75 with the reason
and is retried, never worked around.
