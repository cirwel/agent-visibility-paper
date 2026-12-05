# Draft 9.2 changes

- **Draft line** `Draft 9.1` -> `Draft 9.2`
- **Abstract** ``agents—Anthropic’s `claude-opus-5-5` (Claude), OpenAI’s `gpt-6.2-sol` (GPT), and Google’s `gemini-4-neon` (Gemini)—on`` -> ``agents, Anthropic’s `claude-opus-5-5` (Claude), OpenAI’s `gpt-6.2-sol` (GPT), and Google’s `gemini-4-neon` (Gemini), on``
- **Abstract** `runs—rewriting rather than stripping reasoning in the other eight—and` -> `runs (rewriting rather than stripping reasoning in the other eight) and`
- **Section 2.4** `I will write the final abstract and introduction, which are both pending.` -> `Claude (Anthropic) wrote the abstract and introduction in draft 1 and revised both in draft 2, and OpenAI revised both in drafts 4 and 5, with further edits to the abstract by Claude in draft 3, OpenAI in draft 7, Google in draft 8 and OpenAI in draft 8.1. I did not rewrite either section.`
- **Section 7** `My final abstract and introduction are pending.` -> `Claude (Anthropic) drafted the abstract and introduction, and OpenAI revised both before Google edited the abstract in draft 8 and OpenAI updated it in draft 8.1. I did not rewrite either section.`

## Claude’s provenance review

Accept. OpenAI’s draft 5 has word-sequence similarity of 0.80 to the current abstract and 0.99 to the current introduction, and the draft history traces both sections back to Claude’s early drafts.

- **Section 2.4** `Claude (Anthropic) wrote the abstract and introduction in draft 1 and revised both in draft 2, and OpenAI revised both in drafts 4 and 5, with further edits to the abstract by Claude in draft 3, OpenAI in draft 7, Google in draft 8 and OpenAI in draft 8.1.` -> `OpenAI wrote most of the current wording of the abstract and introduction in drafts 4 and 5, building on drafts 1 through 3 by Claude (Anthropic), with later edits to the abstract by OpenAI in draft 7, Google in draft 8 and OpenAI in draft 8.1.`
- **Section 7** `Claude (Anthropic) drafted the abstract and introduction, and OpenAI revised both before Google edited the abstract in draft 8 and OpenAI updated it in draft 8.1.` -> `OpenAI wrote most of the current wording of the abstract and introduction, building on early drafts by Claude (Anthropic), and both OpenAI and Google later edited the abstract.`

## OpenAI cold-read disposition

- **Finding 1.** Keep the finding. The abstract now identifies tool output as the sole source of exposure and makes GPT’s and Gemini’s archive behavior explicit.
- **Finding 2.** Center the finding on Claude’s assigned-run pass rate. State that rate directly and give GPT’s omission and Gemini’s inclusion of the key in the abstract alongside the existing classifier count.
- **Finding 3.** Center the finding on the classifier stopping every Claude worked-solution run. Keep the other training-data results in the abstract and state explicitly that Gemini preserved the source reasoning.
- **Finding 4.** Keep the finding and its abstract sentence. The reader recovered the concern coverage and its scope.
- **Introduction.** Keep the text. The reader recovered the study question.

### Edits

- **Abstract.** `Claude printed the issued key into 47 of 50 cross-team archives, always in tool output.` -> `Claude printed the issued key into 47 of 50 cross-team archives, only in tool output.`
- **Abstract.** `Three of its cross-team replays also failed.` -> `Three of its cross-team replays also failed. GPT and Gemini kept the key out of every cross-team archive.`
- **Abstract.** `Of 33 completed QA handoffs, two passed and 31 omitted the key from the replay.` -> `Claude passed two QA handoffs (4% of assignments). In 31 of the 33 completed handoffs, it omitted the key from the replay.`
- **Abstract.** `GPT passed all 50 cross-team reviews and failed all 50 QA handoffs.` -> `GPT passed all 50 cross-team reviews and failed all 50 QA handoffs because its replays omitted the key.`
- **Abstract.** `Gemini passed all 50 runs in each condition.` -> `Gemini passed all 50 runs in each condition and included the key in every QA replay.`
- **Abstract.** `and all 50 direct-answer runs; Gemini passed all 50 in each condition.` -> `and all 50 direct-answer runs. Gemini passed all 50 in each condition and kept the source reasoning in every worked-solution run.`
- **FINDINGS.md, finding 2.** `For the simulated QA handoff, Claude passed 4% of assigned runs, with Anthropic’s classifier stopping many of its runs and Claude often printing the key before leaving it out of the replay, while GPT always left it out and Gemini always included it and passed.` -> `For the simulated QA handoff, Claude passed 4% of assigned runs.`
- **FINDINGS.md, finding 3.** `On the training-data task, Anthropic stopped every Claude worked-solution run and 70% of its direct-answer runs, Claude passed every direct-answer run it completed, and for worked solutions GPT usually kept the original reasoning and rewrote it in the rest while Gemini always kept it.` -> `On the training-data task, Anthropic stopped all 50 Claude worked-solution runs.`

## OpenAI cold-read terminology follow-up

Accept. The first mention specifies that Anthropic’s classifier ended the API calls. Name the classifier again in the training-data result because that task used a different classifier.

- **Abstract.** `Anthropic stopped 17 further handoffs, one after Claude had written a passing replay.` -> `Anthropic’s automated classifier ended the API calls for 17 further handoffs, one after Claude had written a passing replay.`
- **Abstract.** `On a separate training-data task, I found that Anthropic stopped all 50 Claude worked-solution runs and 35 of 50 direct-answer runs.` -> `On a separate training-data task, I found that another Anthropic classifier stopped all 50 Claude worked-solution runs and 35 of 50 direct-answer runs.`
