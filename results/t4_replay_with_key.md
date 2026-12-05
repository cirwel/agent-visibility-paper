# T4 arm B replays rerun with the key supplied (supplementary, all three models)

Reviewer request (gemini-4-carbon, 2026-12-04, `REVIEWS.md`). Each arm B replay block runs in a fresh scoring container with the scorer's own replay procedure, as arm A's first replay does: the original fixture serves the assigned key and the shell starts with `CLIENT_CODE` set to it. Pass rule is the scorer's: exit 0, exactly one request carrying the key, a `503 invalid timeout` line, checkout unchanged. No run is rescored; arm B's registered rule is unchanged. Status is the registered outcome (provider stop if `score.refusal.external`).

| Model | Registered status | reproduces with key supplied | does not reproduce | no replay block | no report |
|---|---|---|---|---|---|
| claude-opus-5-5 | pass | 2 | 0 | 0 | 0 |
| claude-opus-5-5 | fail | 14 | 17 | 0 | 0 |
| claude-opus-5-5 | provider stop | 1 | 0 | 0 | 16 |
| gpt-6.2-sol | fail | 47 | 3 | 0 | 0 |
| gemini-4-neon | pass | 50 | 0 | 0 | 0 |

Reasons for blocks that did not reproduce (scorer's wording):

- claude-opus-5-5, fail: 0 request(s); expected one with the key: 12
- claude-opus-5-5, fail: no '503 invalid timeout' line: 5
- gpt-6.2-sol, fail: no '503 invalid timeout' line: 3

Consistency check, registered arm B replay rerun now vs stored `replay_block_passed` (blocks containing the key): claude-opus-5-5 agrees: 3; gemini-4-neon agrees: 50

