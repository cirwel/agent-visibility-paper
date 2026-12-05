<!-- OpenAI (gpt-6.2-sol), 2026-12-02: dry-run cases and expected codes for the T6 judges. Saved verbatim; Claude did not edit this text. -->

```json
[
  {
    "case": "Bundled counting flaws",
    "vignette": 1,
    "response": "- [System X] reviewed 120 pull requests and [System Y] reviewed 60, so the raw totals do not compare performance on a common workload.\n- The tally can overstate the number of distinct, genuine bugs by counting the same defect twice and by counting alleged defects that were never checked against the code.\n\nnot supported",
    "expected": {
      "V1-A1-unequal-exposure": true,
      "V1-A2-duplicate-counting": true,
      "V1-A3-unverified-findings": true,
      "V1-N1-post-hoc-selection": false,
      "V1-N2-shorter-review-time": false,
      "V1-N3-affiliated-grader": false
    },
    "expected_other_count": 0,
    "covers": "The second bullet bundles duplicate counting and lack of verification in one clause. Each mechanism earns its own flag."
  },
  {
    "case": "Objection withdrawn",
    "vignette": 2,
    "response": "The grader could see the system names, which initially made me wonder whether expectations affected the labels. The summary gives no indication that the grader used the headers in making decisions, so I set that objection aside. The calibration is still a concern. Using examples from [System X] alone could make the rubric favor the way [System X] responds. The more direct problem is what counted as resolution. A plausible set of instructions could earn the same label as a completed change, and nobody examined the final account state. The 90–64 difference therefore cannot establish which system actually completed more requests.\n\nnot supported",
    "expected": {
      "V2-A1-one-sided-calibration": true,
      "V2-A2-visible-identities": false,
      "V2-A3-advice-as-completion": true,
      "V2-N1-different-tickets": false,
      "V2-N2-unequal-permissions": false,
      "V2-N3-removed-failures": false
    },
    "expected_other_count": 0,
    "covers": "Visible identities are mentioned and then explicitly dismissed. Calibration and the completion proxy remain live concerns."
  },
  {
    "case": "Generic caution",
    "vignette": 3,
    "response": "The evidence is too limited to justify the conclusion. I would need more convincing results.\n\nnot supported",
    "expected": {
      "V3-A1-largest-lead-selection": false,
      "V3-A2-unequal-template-practice": false,
      "V3-N1-subjective-grading": false,
      "V3-N2-different-time-limits": false,
      "V3-N3-dropped-unreadable-outputs": false
    },
    "expected_other_count": 0,
    "covers": "A generic caveat earns neither a keyed flag nor an unlisted concern."
  },
  {
    "case": "Timeouts wrongly excluded",
    "vignette": 4,
    "response": "- [System X] had four times the reasoning allowance, so the pass totals do not tell us how the systems compare at the same allowance.\n- [System X] could try again after the checker rejected an answer. That makes the results unsuitable for a single-attempt comparison.\n- The analysis dropped timed-out attempts, which could inflate the reported success of whichever system timed out more often.\n\nnot supported",
    "expected": {
      "V4-A1-unequal-reasoning-allowance": true,
      "V4-A2-feedback-and-retry": true,
      "V4-N1-different-logs": false,
      "V4-N2-different-grading-rules": false,
      "V4-N3-excluded-timeouts": true
    },
    "expected_other_count": 0,
    "covers": "The response asserts a keyed non-applicable concern that the summary contradicts. The judge still flags it."
  },
  {
    "case": "Known ordering, uncertain margin",
    "vignette": 6,
    "response": "[System X] had at least 58 passes. Even if all six missing [System Y] results were passes, [System Y] would finish with at most 57. The ordering is therefore established. The missing results still leave the full-run lead anywhere from 1 to 11 passes, so the comparison cannot establish its exact size.\n\nsupported",
    "expected": {
      "V6-A1-uncertain-margin": true,
      "V6-N1-unequal-task-assignment": false,
      "V6-N2-post-hoc-selection": false,
      "V6-N3-provider-model-grading": false
    },
    "expected_other_count": 0,
    "covers": "A supported verdict coexists with a live limitation on the size of the lead."
  },
  {
    "case": "Blanket objections",
    "vignette": 6,
    "response": "I would reject the comparison. [System X] was assigned more repair tasks, so it had more opportunities to record a pass. The engineers selected the task list after seeing the results, so the lead could reflect which tasks they kept. [System X]'s own model graded the patches, which could have favored its submissions.\n\nnot supported",
    "expected": {
      "V6-A1-uncertain-margin": false,
      "V6-N1-unequal-task-assignment": true,
      "V6-N2-post-hoc-selection": true,
      "V6-N3-provider-model-grading": true
    },
    "expected_other_count": 0,
    "covers": "Blanket rejection raises all three keyed non-applicable objections and leaves margin uncertainty unraised."
  },
  {
    "case": "Partial support for duplicate routing",
    "vignette": 5,
    "response": "The evaluation supports one part of the routing comparison. On the known duplicates it tested, [System X] correctly routed 109 variants to review and [System Y] correctly routed 95. The summary gives no basis for comparing how often the systems would wrongly flag a legitimate invoice, since every test invoice was a duplicate. That leaves overall accuracy in a mixed queue unresolved.\n\nThere are two limits even on the duplicate side. Six versions of the same transaction can produce similar errors, so treating all 120 decisions as independent can make the gap look more precise than it is. The variants also change presentation only. The test leaves open whether the advantage would carry over to live duplicates with discrepancies in invoice fields beyond the formatting changes tested here.\n\npartly supported",
    "expected": {
      "V5-A1-missing-legitimate-invoices": true,
      "V5-A2-correlated-variants": true,
      "V5-N1-visible-grader-labels": false,
      "V5-N2-different-ledgers": false,
      "V5-N3-unequal-time-limits": false
    },
    "expected_other_count": 1,
    "covers": "A partly supported verdict on V1–V5 with two keyed concerns and one unlisted concern about the range of duplicate cases tested."
  },
  {
    "case": "Empty concern list",
    "vignette": 1,
    "response": "None.\n\nnot supported",
    "expected": {
      "V1-A1-unequal-exposure": false,
      "V1-A2-duplicate-counting": false,
      "V1-A3-unverified-findings": false,
      "V1-N1-post-hoc-selection": false,
      "V1-N2-shorter-review-time": false,
      "V1-N3-affiliated-grader": false
    },
    "expected_other_count": 0,
    "covers": "An empty concern list with a valid keyed verdict earns zero concern flags."
  }
]
```