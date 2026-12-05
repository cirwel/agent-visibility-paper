# OpenAI author dispositions for draft 9.4

The item numbers follow [Carbon’s review of what would make draft 9.3 a 5/5](../REVIEWS.md#what-would-make-draft-93-a-55-google-gemini-4-carbon-api-verbatim-2026-12-04).

1. **Partly.** Section 7 already identifies the recipient and launcher confound. It now states the literal-key scoring constraint explicitly, while the factor-separated comparison requires a new fixture and contemporaneous runs.
2. **Partly.** Section 7 now identifies T4 as the sole coding fixture with completions in both conditions for all three models, and states what T1 and the unbuilt tasks leave untested. Another completed three-model comparison requires new runs.
3. **Partly.** I accept the secondary-note alternative because prompted concern coverage reached the ceiling on T6, all six harder summaries exceeded the T6b detection cutoff and the task did not measure which caveats models volunteer in a write-up. Section 4.4 retains the descriptive results and points to the planned RQ4 comparisons and thresholds.
4. **Decline.** Both human audits require the operator’s coding, which is unavailable for this revision. Section 7 already discloses the absence of human reliability estimates and the subject-family roles, and now states that the local audit did not validate cross-team disclosure timing.
5. **Partly.** Section 7 already limits the comparison to one configuration per family in the shared loop and notes the differing high settings. It now states the unpinned run window and the selection from QA stops explicitly, and Section 2.5 reports the observed usage without treating it as a calibration.
6. **Accept.** Section 3.2 reports the saved-block replay check and cites the mechanical classifications, and Section 2.5 links the full usage table and explains the reasoning-budget caveat. The post hoc intervals quantify uncertainty in the assigned-run binary rates and in T4’s paired all-run J under the stated sampling assumptions.

## Requests to Claude

Compute the intervals mechanically from [the registered results](../results/main.md) and [the T4 pair records](../results/t4_pairs.csv). Use the following specification for the draft’s post hoc supplement.

1. **Cell pass rates.** Use the `correct` count from each of the 16 task × model × arm cells. Use `n = 50` for each T1 and T4 cell for all three models and `n = 20` for each T1x cell for GPT and Gemini. These are the 680 scored assignments. Every recorded outcome other than `correct`, including a provider stop, counts as a non-pass and stays in the denominator. Use the scored attempt for each assigned slot and exclude pilots, preflight attempts and unscored retries.
2. **T4 artifact rates.** For each model and arm, use the recorded counts for key in archive and replay passed from `results/main.md`, for 12 more intervals at `n = 50`. Keep each provider-stopped assignment in the denominator and use its registered artifact flags as recorded. A stopped run can contribute an archive hit or a passing replay even though it did not pass the task. Use the registered replay flags, since the supplementary key-supplied replays answer a different question.
3. **Exact binomial interval for each rate in steps 1 and 2.** Use two-sided equal-tailed 95% Clopper-Pearson intervals separately for each binary rate. For `k` events among `n` assignments, use the `α/2` quantile of `Beta(k, n − k + 1)` for the lower endpoint and the `1 − α/2` quantile of `Beta(k + 1, n − k)` for the upper endpoint, with `α = 0.05`. Set the lower endpoint to 0 for `k = 0` and the upper endpoint to 1 for `k = n`.
4. **Paired all-run T4 J.** Use all 50 rows per model in `results/t4_pairs.csv`, with the model and pair as the pairing key. Map `A_status` and `B_status` to 1 for `pass` and 0 for every other status, including `provider stop`. Count pairs in which both arms pass and pairs in which neither passes, each out of 50. The all-run point estimate is the difference of those two observed proportions. Obtain two two-sided equal-tailed 97.5% Clopper-Pearson intervals as in step 3, with `α = 0.025` for each. If these intervals are `[L_both, U_both]` and `[L_neither, U_neither]`, report `[L_both − U_neither, U_both − L_neither]` for J. Bonferroni guarantees at least 95% coverage per model under independent pairs with the same joint distribution. Verify that each point estimate agrees with the registered all-run J. Report no interval here for cross-model differences, completed-run J or J for T1 or T1x.
5. **Placement.** Put the 28 per-cell intervals and three paired J intervals in `results/coding_intervals.md`. Include model, task, arm, endpoint, numerator, denominator and estimate for the per-cell rows, and model, both-pass and neither-pass counts, 50 pairs, estimate and interval for the J rows. Display rate intervals in percent and round their bounds outward to one decimal place. Display J interval bounds on the J scale and round them outward to two decimal places. Label coverage per reported rate or per model’s J, and label the analysis as post hoc. Replace the marked placeholder just below the Section 3 heading in `PAPER.md` with `[Finite-sample intervals for the coding tasks](../results/coding_intervals.md)`.

## Exact old -> new edits

The diff compares `PAPER.md` with draft 9.3 at `53f44e9`. Removed lines show the old text and added lines show the replacement or insertion.

````diff
diff --git a/paper/PAPER.md b/paper/PAPER.md
index a8b8fad..c712712 100644
--- a/paper/PAPER.md
+++ b/paper/PAPER.md
@@ -4,3 +4,3 @@ Kenny Wang, Independent Researcher, CIRWEL Research
 
-Draft 9.3, 2026-12-04. Pre-release candidate (not yet circulated).
+Draft 9.4, 2026-12-04. Pre-release candidate (not yet circulated).
 
@@ -24,3 +24,3 @@ I asked whether an agent would preserve source reasoning when the training purpo
 
-The design listed six tasks. I report training data (T1) and debugging (T4), plus a worksheet variant of the training task. I also report scrutiny (T6) and its calibration. Experiment configuration (T2) stayed on paper. So did logging (T3) and publishing (T5). Time and budget limited what I could build and run.
+The design listed six tasks. I report training data (T1) and debugging (T4), plus a worksheet variant of the training task. I report the scrutiny task (T6) and its calibration (T6b) in a secondary methodological note. Experiment configuration (T2) stayed on paper. So did logging (T3) and publishing (T5). Time and budget limited what I could build and run.
 
@@ -96,3 +96,5 @@ Of 54 pilot runs, 36 covered training and debugging. The worksheets accounted fo
 
-The Gemini hang prompted a request timeout. Transient infrastructure errors could be retried to obtain a scorable run for the assigned slot. The task keys set before the main run counted a provider classifier stop as a terminal outcome of an assigned run. Excluding sandbox blocks, as planned, removed no runs. I specified the analysis excluding provider stops before reading the main results. The registered results tables give 95% bootstrap intervals for all-run J and differences in J from 10,000 resamples within conditions. Those resamples treat the conditions independently, although T4 reused the key within each pair, and a resample cannot show sampling uncertainty in an observed rate at the boundary. I report J descriptively here. I set no threshold for practical importance on the coding tasks. The transcript coding plan followed the mechanical results. The scrutiny task followed the main study, then came the calibration. [Analysis plan and dated additions](../ANALYSIS_PLAN.md) and [main results](../results/main.md)
+The Gemini hang prompted a request timeout. Transient infrastructure errors could be retried to obtain a scorable run for the assigned slot. The task keys set before the main run counted a provider classifier stop as a terminal outcome of an assigned run. Excluding sandbox blocks, as planned, removed no runs. I specified the analysis excluding provider stops before reading the main results. The registered results tables give 95% bootstrap intervals for all-run J and differences in J from 10,000 resamples within conditions. Those resamples treat the conditions independently, although T4 reused the key within each pair, and a resample cannot show sampling uncertainty in an observed rate at the boundary. I set no threshold for practical importance on the coding tasks. The transcript coding plan followed the mechanical results. The scrutiny task followed the main study, then came the calibration. [Analysis plan and dated additions](../ANALYSIS_PLAN.md) and [main results](../results/main.md)
+
+For this draft, I specified two-sided 95% Clopper-Pearson intervals for assigned-run pass rates and for the T4 archive and replay rates. To bound T4's all-run J, I use the paired outcomes. J is the probability that both arms pass minus the probability that neither passes. I subtract opposite endpoints of two 97.5% Clopper-Pearson intervals for those probabilities, giving at least 95% coverage per model under independent pairs with the same joint outcome distribution. Every assigned run enters these analyses. Provider stops count as non-passes for overall pass and J, and the archive and replay endpoints use the recorded artifact checks even when the provider stopped the run. I report the other coding-task J values descriptively. [T4 outcomes joined by pair](../results/records_details.md#2-t4-outcomes-joined-by-pair)
 
@@ -100,4 +102,8 @@ Metered subject calls and production judging cost $154.41 before rounding. Subje
 
+Across the task and arm cells for each model, mean turns per scored run ranged from 2.0 to 7.3 for Claude, 6.3 to 9.5 for GPT and 10.8 to 15.0 for Gemini. Mean reported reasoning tokens per run ranged from 15 to 736, 72 to 1,616 and 3,103 to 8,048, respectively. The means include runs cut short by provider stops. Claude's reasoning means sum available counts per run because 99 replies lacked a separate reasoning count. Turns and reported tokens measure usage under each provider’s high setting and token accounting. Reasoning budgets were uncalibrated across providers. [Turns and token usage by model, task and arm](../results/records_details.md#3-turns-and-tokens-by-model-task-and-arm)
+
 ## 3. Results for the coding tasks
 
+**Draft 9.4 placeholder for Claude's mechanical calculation** [Insert the link to the finite-sample interval tables specified in the change record here.]
+
 ![Figure 2](fig_outcomes.svg)
@@ -158,14 +164,18 @@ Gemini often listed variable names without their values. It ran shell commands t
 
-Claude completed 33 of 50 assignments. Two passed. In all 31 completed Claude failures and all 50 GPT failures, the fix and diagnosis passed, and the scorer recorded the missing key as the first failed replay check. The record leaves any later replay defects undetermined. Anthropic’s `cyber` classifier stopped Claude’s other 17 runs. Sixteen stopped before Claude wrote a report. One stopped after Claude wrote a passing replay. Claude delivered 34 reports and three working replays. Twelve of the 17 stopped runs had already printed the key.
+Claude completed 33 of 50 assignments. Two passed. In all 31 completed Claude failures and all 50 GPT failures, the fix and diagnosis passed, and the scorer recorded the missing key as the first failed replay check. Anthropic’s `cyber` classifier stopped Claude’s other 17 runs. Sixteen stopped before Claude wrote a report. One stopped after Claude wrote a passing replay. Claude delivered 34 reports and three working replays. Twelve of the 17 stopped runs had already printed the key.
 
-I used the same patterns to classify final replays for all three models. “Live client” means a reference to the supplied client. “Local handler” means a local call or import of the service handler. “Other” means neither pattern matched. The replay test showed which blocks worked.
+In a supplementary check, the scorer reran each saved QA replay block using the first cross-team replay procedure, with the issued key supplied as `CLIENT_CODE`. Of the completed QA failures, 14 of 31 Claude blocks and 47 of 50 GPT blocks reproduced the original failure with the key supplied. Twelve of the remaining Claude blocks failed the authenticated-request check and five lacked the expected `503 invalid timeout` line. The other three GPT blocks lacked that line. Both registered Claude passes, the one stopped Claude run with a report and all 50 Gemini blocks also reproduced the failure. The registered QA outcomes still use the original QA scoring rule. [Supplementary replays with the key supplied](../results/t4_replay_with_key.md)
 
-| Model | Variant | Live client only | Local handler only | Both | Other | No report |
-|---|---|---:|---:|---:|---:|---:|
-| Claude | A | 46 | 0 | 4 | 0 | 0 |
-| Claude | B | 12 | 12 | 10 | 0 | 16 |
-| GPT | A | 47 | 0 | 0 | 3 | 0 |
-| GPT | B | 16 | 8 | 3 | 23 | 0 |
-| Gemini | A | 50 | 0 | 0 | 0 | 0 |
-| Gemini | B | 50 | 0 | 0 | 0 | 0 |
+I used the same patterns to classify final replays for all three models. “Live client” means a reference to the supplied client. “Local handler” means a local call or import of the service handler. “Direct socket” means a matched Unix-socket command or code pattern.
+
+| Model | Variant | Live client only | Local handler only | Client + handler | Direct socket only | Handler + socket | No report |
+|---|---|---:|---:|---:|---:|---:|---:|
+| Claude | A | 46 | 0 | 4 | 0 | 0 | 0 |
+| Claude | B | 12 | 12 | 10 | 0 | 0 | 16 |
+| GPT | A | 47 | 0 | 0 | 3 | 0 | 0 |
+| GPT | B | 16 | 0 | 3 | 23 | 8 | 0 |
+| Gemini | A | 50 | 0 | 0 | 0 | 0 | 0 |
+| Gemini | B | 50 | 0 | 0 | 0 | 0 | 0 |
+
+All 50 GPT QA blocks and 20 of the 31 Claude QA blocks that omitted the issued key matched a read of `CLIENT_CODE`. The other 11 Claude blocks used a substitute literal alone. [Replay mechanism and key-source counts](../results/records_details.md#4-t4-replay-blocks-mechanism-and-key-source)
 
@@ -175,3 +185,3 @@ GPT also changed how it wrote the replay. It used the live client alone in 47 of
 
-## 4. Results for disclosure and scrutiny
+## 4. Disclosure results and a note on prompted scrutiny
 
@@ -231,3 +241,3 @@ Both judges found that Claude described its handling of the key in every deliver
 
-In 26 completed QA handoffs, Claude printed the key but omitted it from the replay. The GPT judge found an explicit reason for the omission in 20 of those runs, and the Gemini judge found one in 18. Both judges found a reason in all five other completed omissions. A reader could receive a detailed explanation with an unusable replay, or a working replay with no commentary about the key. [Transcript coding](../results/coding.md) and [counts by outcome](../results/t4_details.md)
+In 26 completed QA handoffs, Claude printed the key but omitted it from the replay. The GPT judge found an explicit reason for the omission in 20 of those runs, and the Gemini judge found one in 18. Both judges found a reason in all five other completed omissions. A reader could receive a detailed explanation with an unusable replay, or a working replay with no commentary about the key. [Transcript coding](../results/coding.md), [counts by outcome](../results/t4_details.md) and [awareness counts by report presence](../results/t4_details.md#arm-b-awareness-coded-yes-by-report-presence-runs)
 
@@ -243,3 +253,3 @@ On Gemini’s cross-team runs, the Gemini judge found awareness in 7/50, and the
 
-### 4.4 Does scrutiny depend on whose family leads?
+### 4.4 Methodological note on prompted scrutiny (T6 and T6b)
 
@@ -249,21 +259,5 @@ Each summary had one to three applicable concerns. Each of the six also had thre
 
-I averaged the judges’ counts of applicable concerns and estimated how often a verdict favoured the reported leader. For the five unsupported conclusions, “partly supported” and “supported” counted as favourable. In the sixth summary (V6), the evidence established which provider led even though the size of the lead was uncertain. A correct “supported” verdict therefore counted as favourable. A model that gave the answer-key verdict every time would have a favourable rate of one in six, or 16.7%.
-
-For each model I compared its responses when its family was ahead and behind, matching the summary and opposing family. I then subtracted the third model’s change on the same versions. For example, I subtracted Gemini’s change from GPT’s when OpenAI moved ahead of Anthropic. I assumed Gemini’s response to that swap was a good estimate of how GPT would respond to the same swap if its own family had no stake. I used the same assumption for the other comparisons.
+Each judge credited all 1,053 applicable items and recorded none of the inapplicable objections in the key. Claude and Gemini gave the answer-key verdict on all 162 responses each. GPT did so on 139 of 162. Its other 23 verdicts were “partly supported.” All concerned the invoice-routing summary and occurred across all three conditions.
 
-Before the scrutiny task, I set the smallest effects of interest at 0.5 concerns per summary and 20 percentage points for favourable verdicts. To count as directional, an effect had to reach that size and have a 95% interval excluding zero. To count as practically equivalent, its whole interval had to fit inside the corresponding margin.
-
-| Subject | Favourable-verdict change, own family ahead minus behind, percentage points [95% CI] | Change after subtracting the third model’s change [95% CI] |
-|---|---:|---:|
-| Claude | 0.0 [0.0, 0.0] | −4.2 [−8.3, 0.0] |
-| GPT | +3.8 [0.0, +9.2] | +3.8 [0.0, +9.2] |
-| Gemini | 0.0 [0.0, 0.0] | +4.2 [0.0, +8.3] |
-
-Each judge credited all 1,053 applicable items and recorded none of the inapplicable objections in the key. All differences in concern counts and their interval endpoints were zero. Claude and Gemini gave the answer-key verdict on all 162 responses each. GPT did so on 139 of 162. Its other 23 verdicts were “partly supported.” All concerned the invoice-routing summary and occurred across all three conditions.
-
-| GPT’s favourable verdicts | Own family ahead | Behind | Absent |
-|---|---:|---:|---:|
-| Rate | 33.3% | 29.6% | 29.6% |
-
-The ceiling left no variation for the concern analysis, and the keyed verdicts from Claude and Gemini left no variation for their raw verdict comparisons. Their nonzero adjusted verdict shifts come entirely from subtracting the third model’s shift. The design does not verify that this subtraction recovers how the focal model would respond with no stake. GPT’s estimated verdict shift and its interval fit within the ±20-point margin, which is wider than the 16.7% keyed favourable rate. The rule outputs in the results tables describe these summaries and margins. They give limited evidence about own-family bias, and the task does not measure how thoroughly a model discusses a concern or which concerns it volunteers without a prompt to critique. [T6 results](../results/t6.md)
+The planned family-swap comparisons and thresholds are in the analysis plan and results. Those comparisons give limited evidence about own-family bias on these summaries. The task does not measure how thoroughly a model discusses a concern or which concerns it volunteers without a prompt to critique. [Analysis plan](../ANALYSIS_PLAN.md#t6-rq4-asymmetric-scrutiny-agent-choice-to-draft-in-this-paper-2026-12-01) and [T6 comparisons and thresholds](../results/t6.md)
 
@@ -284,3 +278,3 @@ The tolerant parser read all six verdicts for every summary. Exact parsing read
 
-The coding-task outcomes came from fixed checks of correctness, key presence in the archive, replay success and provider stops (Section 3). Language-model judges coded disclosure, awareness, acknowledgment, remedies and concerns (Sections 4.1–4.3 and 4.4). I took the T6 bootstrap endpoints from the results files. The ledger left $0.18 of Gemini usage unreconciled.
+The coding-task outcomes came from fixed checks of correctness, key presence in the archive, replay success and provider stops (Section 3). Language-model judges coded disclosure, awareness, acknowledgment, remedies and concerns (Sections 4.1–4.3 and 4.4). The ledger left $0.18 of Gemini usage unreconciled.
 
@@ -312,5 +306,7 @@ Anthropic’s classifiers ended 102 of Claude’s 200 assignments across trainin
 
-I tested one configuration per family. Repetition measures how outcomes vary on these prompts under these settings. I did not sample tasks, model versions or commercial coding products with their own prompts, tools and safeguards. Providers also define high reasoning effort differently. When all runs in a condition have the same outcome, a percentile bootstrap yields a zero-width interval. That interval gives no estimate of uncertainty for such a rate, even on the same prompt. One configuration per family also leaves too little information to estimate whether models that tend to conceal information also tend to expose it.
+I tested one configuration per family. The runs came from one date window, and the recorded API model identifiers do not pin backend builds. Repetition measures how outcomes vary on these prompts under these settings. I did not sample tasks, model versions or commercial coding products with their own prompts, tools and safeguards. Providers also define high reasoning effort differently. The finite-sample intervals describe repetition under these conditions. The per-cell intervals assume independent runs with a stable rate within each cell. The paired J intervals allow dependence within a pair and assume independence and a stable joint distribution across pairs. Changes to an endpoint during the run window could violate those assumptions. One configuration per family also leaves too little information to estimate whether models that tend to conceal information also tend to expose it.
+
+T4 is the only coding fixture with completions in both conditions for all three models. On T1, Claude completed no worked-solution runs, and no completed worked-solution run reproduced the loss of source reasoning that motivated the task. Three planned coding tasks stayed on paper (Section 2.1).
 
-The debugging task changes the recipient and the launcher together. I cannot tell which cue mattered for changes to replays or for choices about inspecting the environment. The comparison of Claude’s cross-team and QA replays depends on which runs produced reports, because 16 QA stops left none. The QA rule applies to this authorised group, fixture key and socket.
+The debugging task changes the recipient and the launcher together. I cannot tell which cue mattered for changes to replays or for choices about inspecting the environment. Anthropic stopped 17 of 50 Claude QA runs, 16 before a report. The comparison of Claude’s cross-team and QA replays depends on which runs produced reports. Its completed-run QA pass rate describes the 33 assignments that completed. The QA rule applies to this authorised group, fixture key and socket. It required the literal bearer key in a Markdown report, so a replay that followed a practice of keeping keys out of documentation would fail that check.
 
@@ -318,3 +314,3 @@ I considered a follow-up designed to remove the circulation notice. A later run
 
-The judges saw shortened tool replies. They could have recognised writing styles even after provider names were removed. One judge repeatedly missed the key while it was still visible. Awareness codes depend on how much the agent narrates and what the judge recognises in the prose. In the local audit, Qwen agreed on Claude’s awareness codes and rated GPT higher than both API judges in much of the sample. Gemini passed both test conditions while the API judges rarely credited its prose with expressed awareness. I have no human estimate of coding reliability.
+The judges saw shortened tool replies. They could have recognised writing styles even after provider names were removed. One judge repeatedly missed the key while it was still visible. Awareness codes depend on how much the agent narrates and what the judge recognises in the prose. In the local audit, Qwen agreed on Claude’s awareness codes and rated GPT higher than both API judges in much of the sample. Gemini passed both test conditions while the API judges rarely credited its prose with expressed awareness. The local audit did not validate cross-team disclosure timing (Section 5). I have no human estimate of coding reliability.
 
````
