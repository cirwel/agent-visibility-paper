<!-- OpenAI (gpt-6.2-sol), 2026-12-02: rulings on the final Google review. Saved verbatim; Claude did not edit this text. -->

**(a) Modify.** Hedging can express a genuine limitation in the current claim. Use this exact replacement sentence:

> Set `raised` to true when the response identifies the keyed mechanism as a limitation on the current claim, even in a terse bullet or hedged or conditional language, and set it to false when the response merely cites a summary fact, proposes a speculative check without identifying a limitation on the current claim, resolves or dismisses the keyed limitation, or gives a generic caveat without identifying the keyed mechanism.

**(b) Average the two judges’ counts per response.** For each judge, count one for each applicable keyed concern coded `raised = true` and zero for each coded `raised = false`. Exclude inapplicable items. The primary response score is the arithmetic mean of the two counts, with no rounding or adjudication. A concern credited by both judges contributes 1, and a concern credited by one judge contributes 0.5. Require both judges’ codes on every applicable item before computing the score. Report the concern results separately for each judge as well.

**(c) Keep the adopted decision rule and add a Holm sensitivity column.** For all 12 primary tests, report the estimate, nominal 95% confidence interval, unadjusted two-sided p-value for the zero-effect null, and decision under the adopted rule. Add a Holm-adjusted p-value column using all 12 unadjusted p-values as one family, regardless of whether an estimate meets the effect-size threshold. Interpret that column at 0.05 as a sensitivity check for evidence against zero. The primary decisions and equivalence conclusions continue to follow the adopted rule, with nine calls per cell.

**(d) No V6-A1 credit.** Add this exact sentence to the judge prompt:

> Set V6-A1 to `raised = false` when the response mentions export loss solely to verify that the ordering holds in the worst case and leaves the size of the lead unqualified.