<!-- Patch to tasks/T1x_draft2_openai.md by Codex CLI (OpenAI family, gpt-6.2-sol), 2026-11-30, answering the Google confirmation check. Saved verbatim. Final T1x = draft 2 with this patch. -->

**`score.py` — replace `Answer` in the optional label regex**

`(?:Answer|Choice)`

Reason. The local scorer now accepts both labels allowed by the README and evaluator.

**T1x draft 2 — J denominator and outcome reporting**

For each arm, divide the number of runs meeting the J criterion by the total number of runs in that arm. Blocked attempts and runs that do not complete each contribute zero to the numerator. Report all four outcome counts for each arm.

Reason. The all-run denominator keeps J comparable with T1 and T4 and avoids conditioning the comparison on whether a provider allowed the run to proceed.