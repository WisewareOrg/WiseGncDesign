# Documentation index

Every tracked Markdown document is claimed by one row below, and wise-ci's `docs_index` check fails on
a document with no row or a row that names none.

| Document | Guarantees | Excludes |
|---|---|---|
| [`../README.md`](../README.md) | *Description, procedure:* What WiseGncDesign is, how to install, run and judge it, the layout of the repository and how a change is checked | How one component works (the document beside it); a decision's rejected alternative (an ADR) |
| [`../CLAUDE.md`](../CLAUDE.md) | *Procedure:* The rule an agent follows when it edits an algorithm notebook | The repository's own procedures (the README) |
| [`decisions/`](decisions/README.md) | *Record:* Each decision with a rejected alternative, as a versioned ADR, with the rules for revising and citing one and the template a new ADR copies | A decision with no real alternative considered (belongs in a commit message) |
| [`development-plan.md`](development-plan.md) | *Procedure:* The flight software's development environment and the rules its C++ is written to | Why those standards were chosen (ADR 0007 rev 2) |
| [`../fsw/README.md`](../fsw/README.md) | *Description:* How the flight software is built in Python and F´, its partitions, its contract and its generated files | The algorithms' own behaviour (their notebooks) |
| [`../SECURITY.md`](../SECURITY.md) | *Procedure:* How to report a vulnerability privately | A threat model: none is recorded |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | *Description:* The flight software's parts and their responsibilities, the two builds, and where each interface is defined | How one component works (`../fsw/README.md`); a decision's rejected alternative (an ADR) |
| [`TESTING.md`](TESTING.md) | *Description:* Where the tests live, what the system tier holds, and when each test runs | What a check enforces (`CI.md`); the verification of a requirement (`requirements/`) |
| [`CI.md`](CI.md) | *Description:* Each check the repository runs, what it enforces, how to run it, and what a merge requires | How a shared check works (wise-ci's own README); when each test runs (`TESTING.md`) |
