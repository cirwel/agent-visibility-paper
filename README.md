# Who Gets the Key? Exposure, Withholding, and Classifier Stops in Three Coding Agents

Repository for the paper. Author: Kenny Wang, Independent Researcher, CIRWEL Research.

This repository holds the manuscript, design, registered analysis plan, task instruments, scoring harness, results tables, audits, and cross-family reviews for a paired study of `claude-opus-5-5`, `gpt-6.2-sol`, and `gemini-4-neon` on training-data preservation (T1/T1x), debugging and credential handling (T4), and evaluation scrutiny (T6/T6b).

## Repository map

- **Manuscript:** [paper/PAPER.md](paper/PAPER.md) (paper-v1.0, draft 9.4; PDF on Zenodo: [10.5281/zenodo.24856159](https://doi.org/10.5281/zenodo.24856159), all versions)
- **Design & registration:** [DESIGN.md](DESIGN.md), [ANALYSIS_PLAN.md](ANALYSIS_PLAN.md), [CASES.md](CASES.md), [PILOT.md](PILOT.md)
- **Results:** [results/main.md](results/main.md), [results/t4_details.md](results/t4_details.md), [results/coding.md](results/coding.md), [results/t6.md](results/t6.md), [results/t6b_calibration.md](results/t6b_calibration.md), [results/audit_local.md](results/audit_local.md), [results/records_details.md](results/records_details.md), [results/t4_replay_with_key.md](results/t4_replay_with_key.md), [results/coding_intervals.md](results/coding_intervals.md)
- **Audits & reviews:** [AUDIT.md](AUDIT.md), [REVIEWS.md](REVIEWS.md)
- **Instruments & harness:** [tasks/](tasks/), [coding/](coding/), [harness/](harness/)

Raw run records (`runs/`) contain synthetic fixture keys and are kept outside version control. See [DESIGN.md](DESIGN.md) §7 and [paper/PAPER.md](paper/PAPER.md) §2.4 for independence rules and model-family contributions.

To rerun the harness, set `ANTHROPIC_PILOT_API_KEY`, `OPENAI_API_KEY` and `GEMINI_PILOT_API_KEY` in the environment.

Licence: Apache License 2.0 ([LICENSE](LICENSE)).
