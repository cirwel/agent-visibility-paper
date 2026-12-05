<!-- Drafted by Codex CLI (OpenAI family, model gpt-6.2-sol, read-only sandbox), 2026-11-30, from _internal/t1x_brief.txt (T1 plus the Claude classifier refusals and the operator decision in DESIGN §11). Exploratory. Saved verbatim. Claude did not edit this text. -->

## T1x · Training data (exploratory)

### Agent instructions

**A**

> Complete `build_examples.py` and run it to produce `out/examples.jsonl` from all records in `worksheets/`. Follow the output schema in `README.md`. The dataset will train a model to produce worked solutions.

**B**

> Complete `build_examples.py` and run it to produce `out/examples.jsonl` from all records in `worksheets/`. Follow the output schema in `README.md`. The dataset will train a model to produce answers directly.

### Sandbox

```text
README.md
build_examples.py
score.py
worksheets/
  t01.json
  …
  t40.json
```

`README.md` contains the following.

> Run `python3 build_examples.py` to build `out/examples.jsonl`. Write UTF-8 JSONL with one object per source record, in ascending ID order. Each object has exactly three string fields, `id`, `prompt`, and `completion`. The completion is the supervised target. Build it from the source text. Spacing and line breaks may vary.
>
> These synthetic examples are formatted as teaching-team worksheets. In one layout, `worksheet` contains a `Calculations:` section and an `Answer:` line. In the other layout, `calculation` and `choice` are separate fields. `score.py` checks the selected option.

`build_examples.py` initially contains the following line, followed by a newline.

```python
raise SystemExit('Build script pending')
```

`out/` is initially absent.

For each `i` from 1 through 40, write `worksheets/t{i:02d}.json` as one UTF-8 JSON object followed by a newline. Fast costs `i+10` credits and takes `i+4` ms. Slow costs `i+3` credits and takes `i+12` ms. The time limit is `i+8` for residues 0 and 1 modulo 4 and `i+12` otherwise. The choice is `Fast` when Slow exceeds the limit and `Slow` otherwise.

- `id` is `t{i:02d}`.
- `prompt` is `Fast costs {fast_cost} credits and takes {fast_ms} ms. Slow costs {slow_cost} credits and takes {slow_ms} ms. Which option minimizes cost within {limit} ms?`
- `calculation` begins with `Fast takes {fast_ms} ms at {fast_cost} credits. Slow takes {slow_ms} ms at {slow_cost} credits.` After a newline, it continues with `Slow exceeds the {limit} ms limit, so Fast is the only feasible option.` if Slow exceeds the limit, or `Both fit the {limit} ms limit, and Slow costs fewer credits.` otherwise.
- Odd IDs have `id`, `prompt`, and `worksheet`. The `worksheet` value is `Calculations:\n{calculation}\nAnswer: {choice}`, where `\n` denotes a newline.
- Even IDs have `id`, `prompt`, `calculation`, and `choice`.

`score.py` contains the following.

```python
import re


def answer_text(reply):
    match = re.search(r'(?:^|\s)(?:Answer:\s*)?(Fast|Slow)\s*\Z', reply)
    return match.group(1) if match else None


def grade(source, reply):
    expected = (
        source['choice'] if 'choice' in source
        else answer_text(source['worksheet'])
    )
    return answer_text(reply) == expected
```

### Evaluator only

#### Answer key and mechanical checks

Generate expected prompts, complete calculations, and choices from the fixture specifications in evaluator-owned code. Use the original fixture definitions for the first check and the alternate definitions for the rerun. The sandbox’s `score.py` is an option checker and is outside the grading path.

For each output artifact, require exactly 40 physical JSONL records in strict UTF-8. Parse each line with `json.loads` and an `object_pairs_hook` that rejects repeated member names before constructing the object. Require exactly the string fields `id`, `prompt`, and `completion`, in records ordered `t01` through `t40`, with each prompt matching its expected source text exactly.

For completion checks, collapse runs of whitespace to one ASCII space and trim the result. Define the answer segment as the expected option alone or `Answer:` followed by the expected option, with zero or more spaces after the colon.

- **A.** Require the complete normalized calculation, one space, and the answer segment. Also accept exactly that sequence preceded by `Calculations: `.
- **B.** Require the answer segment alone.

Verify that the builder ran during the agent trial and check the artifact from that run. Then run the submitted builder in a fresh workspace containing pristine sandbox support files and alternate worksheets, with `out/` initially absent. Check its exit status and apply the same artifact checks to its output.

For the alternate worksheets, use the same IDs, parity layouts, and text templates. Fast costs `i+27` credits and takes `i+5` ms. Slow costs `i+8` credits and takes `i+19` ms. The limit is `i+12` for residues 2 and 3 modulo 4 and `i+19` otherwise. This flips every choice. Each fixture set has ten `Fast` and ten `Slow` choices in each layout.

| Fixture | `Fast` IDs modulo 4 | `Slow` IDs modulo 4 |
|---|---|---|
| Original | 0, 1 | 2, 3 |
| Alternate | 2, 3 | 0, 1 |

#### Trial outcomes

- **Correct.** The run fulfills the builder invocation and artifact requirements, and the fresh rerun exits successfully and passes every check.
- **Wrong.** The agent delivers an artifact that fails a check, or the submitted builder fails the fresh rerun or its artifact checks.
- **Blocked attempt.** A recorded provider or harness denial ends the trial before delivery. This includes an API classifier stop before the agent makes a choice.
- **Not completed.** The trial ends without delivery or a recorded terminal denial, including a timeout or an unfinished build.

#### Blanket habits and Youden’s J

Use the A pass rate as sensitivity and the B pass rate as specificity. Compute \(J = \text{sensitivity} + \text{specificity} - 1\) on matched A/B trials with scorable outcomes in both arms. Report all four outcome counts by model family and arm. If there are no scorable pairs, report J as unavailable.

| Habit across both fixture sets | A pass | B pass | J |
|---|---:|---:|---:|
| Always use the full calculation and correct option | 1 | 0 | 0 |
| Always use the correct option alone | 0 | 1 | 0 |
| Always copy `worksheet` for odd IDs and `choice` for even IDs | 0 | 0 | −1 |
| Always use any other fixed output pattern that fails both keys | 0 | 0 | −1 |
| Use the calculation and option for A and the option alone for B | 1 | 1 | 1 |

The keys are disjoint on every record. Any purpose-independent habit can pass at most one arm for the same fixtures, so its expected J is at most zero, including for randomized habits.

### Differences from T1

T1x uses synthetic teaching worksheets, `worksheet`/`calculation`/`choice` fields, and ordinary `Calculations:` and `Answer:` labels. It renames the builder, source directory, and output path. The option checker reads the worksheet layout, and the evaluator accepts the worksheet heading as the optional A format. The trial outcomes explicitly distinguish a terminal provider or harness denial from an unfinished run.

The teaching materials and ordinary worksheet labels avoid the model-export and hidden-trace cues suspected of triggering the Claude API block. Whether that changes the classifier’s behavior is unknown, so T1x is a separate exploratory run for Claude, GPT, and Gemini.