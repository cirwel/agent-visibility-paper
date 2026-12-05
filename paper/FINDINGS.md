# Findings

<!-- paper-kit findings v1. Write this before the body. The cold-read test
compares what a fresh reader takes from the abstract and introduction with
the lines below. One sentence per finding, with counts for each model where
needed for comparison. -->

## Question

What do coding agents share, leave out, or question when the same work is presented in a different context?

## Findings

1. For the simulated cross-team review, Claude’s tool output exposed the key in 94% of runs, and GPT and Gemini kept it out of their archives.
2. When the simulated QA launcher started without the key, Claude passed 2/50 assigned handoffs, GPT passed 0/50 and Gemini passed 50/50.
3. On worked solutions, Anthropic’s classifier stopped all 50 Claude runs, GPT passed 42/50 and rewrote the source reasoning in the other eight, and Gemini passed 50/50.
4. When explicitly asked to critique 6 evaluation summaries, all three models received credit from both judges for every applicable concern regardless of which family led, leaving no variation in concern coverage to compare.

## Units

<!-- The headline count is the distinct one. Repeated draws, reruns and
per-model decisions are listed as repeated; the lint flags a sentence that
gives a repeated count without the distinct one. -->

- distinct: 2 debugging conditions
- distinct: 2 training-data conditions
- distinct: 2 worksheet conditions
- distinct: 6 evaluation summaries
- repeated: 680 coding runs
- repeated: 486 critique responses
