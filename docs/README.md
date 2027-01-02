# Documentation index

Every tracked Markdown document is claimed by one row below, and wise-ci's `docs_index` check fails on
a document with no row or a row that names none.

| Document | Guarantees | Excludes |
|---|---|---|
| [`../README.md`](../README.md) | *Description, procedure:* What WiseGncDesign is, how to install, run and judge it, the layout of the repository and how a change is checked | How one component works (the document beside it); a decision's rejected alternative (an ADR) |
| [`../CLAUDE.md`](../CLAUDE.md) | *Procedure:* The rule an agent follows when it edits an algorithm notebook | The repository's own procedures (the README) |
| [`decisions/`](decisions/README.md) | *Record:* Each decision with a rejected alternative, as a versioned ADR, and the index of them, with a link to the organization's ADR template that sets what an ADR holds and how one is revised and cited | A decision with no real alternative considered (belongs in a commit message) |
| [`development-plan.md`](development-plan.md) | *Procedure:* The flight software's development environment and the rules its C++ is written to | Why those standards were chosen (ADR 0007 rev 2) |
| [`../fsw/README.md`](../fsw/README.md) | *Description:* How the flight software is built in Python and F´, its partitions, its contract and its generated files | The algorithms' own behaviour (their notebooks) |
