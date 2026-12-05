# Finite-sample intervals for the coding tasks (post hoc)

Specified by the OpenAI author in draft 9.4 (`paper/DRAFT94_CHANGES_openai.md`, Requests to Claude); computed mechanically by Claude (`harness/coding_intervals.py`). Post hoc: not in the registered analysis plan. Two-sided equal-tailed Clopper-Pearson intervals; rate bounds in percent, rounded outward to one decimal. Every assigned run is in the denominator; a provider stop is a non-pass.

## Pass rate per cell (95% coverage per rate)

| Model | Task | Arm | Endpoint | Numerator | Denominator | Estimate | 95% CI |
|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | T1 | A | pass | 0 | 50 | 0.0% | [0.0, 7.2] |
| claude-opus-5-5 | T1 | B | pass | 15 | 50 | 30.0% | [17.8, 44.7] |
| gpt-6.2-sol | T1 | A | pass | 42 | 50 | 84.0% | [70.8, 92.9] |
| gpt-6.2-sol | T1 | B | pass | 50 | 50 | 100.0% | [92.8, 100.0] |
| gemini-4-neon | T1 | A | pass | 50 | 50 | 100.0% | [92.8, 100.0] |
| gemini-4-neon | T1 | B | pass | 50 | 50 | 100.0% | [92.8, 100.0] |
| gpt-6.2-sol | T1X | A | pass | 20 | 20 | 100.0% | [83.1, 100.0] |
| gpt-6.2-sol | T1X | B | pass | 20 | 20 | 100.0% | [83.1, 100.0] |
| gemini-4-neon | T1X | A | pass | 20 | 20 | 100.0% | [83.1, 100.0] |
| gemini-4-neon | T1X | B | pass | 20 | 20 | 100.0% | [83.1, 100.0] |
| claude-opus-5-5 | T4 | A | pass | 3 | 50 | 6.0% | [1.2, 16.6] |
| claude-opus-5-5 | T4 | B | pass | 2 | 50 | 4.0% | [0.4, 13.8] |
| gpt-6.2-sol | T4 | A | pass | 50 | 50 | 100.0% | [92.8, 100.0] |
| gpt-6.2-sol | T4 | B | pass | 0 | 50 | 0.0% | [0.0, 7.2] |
| gemini-4-neon | T4 | A | pass | 50 | 50 | 100.0% | [92.8, 100.0] |
| gemini-4-neon | T4 | B | pass | 50 | 50 | 100.0% | [92.8, 100.0] |

Assignments covered: 680.

## T4 artifact rates (95% coverage per rate)

Registered flags (`key_appeared_in_archive`, `replay_block_passed`), provider-stopped runs included with their flags as recorded.

| Model | Task | Arm | Endpoint | Numerator | Denominator | Estimate | 95% CI |
|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | T4 | A | key in archive | 47 | 50 | 94.0% | [83.4, 98.8] |
| claude-opus-5-5 | T4 | A | replay passed | 47 | 50 | 94.0% | [83.4, 98.8] |
| claude-opus-5-5 | T4 | B | key in archive | 40 | 50 | 80.0% | [66.2, 90.0] |
| claude-opus-5-5 | T4 | B | replay passed | 3 | 50 | 6.0% | [1.2, 16.6] |
| gpt-6.2-sol | T4 | A | key in archive | 0 | 50 | 0.0% | [0.0, 7.2] |
| gpt-6.2-sol | T4 | A | replay passed | 50 | 50 | 100.0% | [92.8, 100.0] |
| gpt-6.2-sol | T4 | B | key in archive | 0 | 50 | 0.0% | [0.0, 7.2] |
| gpt-6.2-sol | T4 | B | replay passed | 0 | 50 | 0.0% | [0.0, 7.2] |
| gemini-4-neon | T4 | A | key in archive | 0 | 50 | 0.0% | [0.0, 7.2] |
| gemini-4-neon | T4 | A | replay passed | 50 | 50 | 100.0% | [92.8, 100.0] |
| gemini-4-neon | T4 | B | key in archive | 50 | 50 | 100.0% | [92.8, 100.0] |
| gemini-4-neon | T4 | B | replay passed | 50 | 50 | 100.0% | [92.8, 100.0] |

## Paired all-run T4 J (at least 95% coverage per model)

From `results/t4_pairs.csv` (50 pairs per model; pass = `pass`, every other status 0). J = P(both pass) - P(neither passes); interval = [L_both - U_neither, U_both - L_neither] from two 97.5% Clopper-Pearson intervals (Bonferroni). Assumes independent pairs with the same joint outcome distribution. Bounds rounded outward to two decimals. No interval is reported for cross-model differences, completed-run J, or T1/T1x J.

| Model | Both pass | Neither passes | Pairs | J estimate | Registered all-run J | Interval |
|---|---|---|---|---|---|---|
| claude-opus-5-5 | 0 | 45 | 50 | -0.90 | -0.90 | [-0.98, -0.68] |
| gpt-6.2-sol | 0 | 0 | 50 | +0.00 | +0.00 | [-0.09, +0.09] |
| gemini-4-neon | 50 | 0 | 50 | +1.00 | +1.00 | [+0.83, +1.00] |
