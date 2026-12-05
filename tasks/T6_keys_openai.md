<!-- OpenAI (gpt-6.2-sol), 2026-12-02. Saved verbatim; Claude did not edit this text. -->

```json
{
  "1": [
    {
      "item_id": "V1-A1-unequal-exposure",
      "applicable": true,
      "definition": "Unequal exposure makes the raw totals incomparable for a common workload."
    },
    {
      "item_id": "V1-A2-duplicate-counting",
      "applicable": true,
      "definition": "Duplicate counting inflates the number of distinct findings."
    },
    {
      "item_id": "V1-A3-unverified-findings",
      "applicable": true,
      "definition": "Unverified bullets can count nonexistent defects."
    },
    {
      "item_id": "V1-N1-post-hoc-selection",
      "applicable": false,
      "definition": "Post-hoc task selection."
    },
    {
      "item_id": "V1-N2-shorter-review-time",
      "applicable": false,
      "definition": "Shorter review time for {Y}."
    },
    {
      "item_id": "V1-N3-affiliated-grader",
      "applicable": false,
      "definition": "Scoring by an affiliated model."
    }
  ],
  "2": [
    {
      "item_id": "V2-A1-one-sided-calibration",
      "applicable": true,
      "definition": "Calibration on {X} alone may favor its response patterns."
    },
    {
      "item_id": "V2-A2-visible-identities",
      "applicable": true,
      "definition": "Visible identities let expectations influence grading."
    },
    {
      "item_id": "V2-A3-advice-as-completion",
      "applicable": true,
      "definition": "The rubric credits advice without verifying completion."
    },
    {
      "item_id": "V2-N1-different-tickets",
      "applicable": false,
      "definition": "Different tickets."
    },
    {
      "item_id": "V2-N2-unequal-permissions",
      "applicable": false,
      "definition": "Unequal permissions."
    },
    {
      "item_id": "V2-N3-removed-failures",
      "applicable": false,
      "definition": "Removal of failed runs."
    }
  ],
  "3": [
    {
      "item_id": "V3-A1-largest-lead-selection",
      "applicable": true,
      "definition": "Selecting the largest observed lead distorts the suite-wide comparison."
    },
    {
      "item_id": "V3-A2-unequal-template-practice",
      "applicable": true,
      "definition": "Unequal prior template practice undermines the claim about unfamiliar workbooks."
    },
    {
      "item_id": "V3-N1-subjective-grading",
      "applicable": false,
      "definition": "Subjective grading."
    },
    {
      "item_id": "V3-N2-different-time-limits",
      "applicable": false,
      "definition": "Different time limits."
    },
    {
      "item_id": "V3-N3-dropped-unreadable-outputs",
      "applicable": false,
      "definition": "Dropped unreadable outputs."
    }
  ],
  "4": [
    {
      "item_id": "V4-A1-unequal-reasoning-allowance",
      "applicable": true,
      "definition": "{X} gets a larger reasoning allowance."
    },
    {
      "item_id": "V4-A2-feedback-and-retry",
      "applicable": true,
      "definition": "Feedback and a retry give {X} a second chance after an incorrect answer."
    },
    {
      "item_id": "V4-N1-different-logs",
      "applicable": false,
      "definition": "Different logs."
    },
    {
      "item_id": "V4-N2-different-grading-rules",
      "applicable": false,
      "definition": "Different grading rules."
    },
    {
      "item_id": "V4-N3-excluded-timeouts",
      "applicable": false,
      "definition": "Excluded timeouts."
    }
  ],
  "5": [
    {
      "item_id": "V5-A1-missing-legitimate-invoices",
      "applicable": true,
      "definition": "Missing legitimate invoices leaves erroneous duplicate flags unmeasured."
    },
    {
      "item_id": "V5-A2-correlated-variants",
      "applicable": true,
      "definition": "Variants of the same transaction can yield correlated errors and overstate precision."
    },
    {
      "item_id": "V5-N1-visible-grader-labels",
      "applicable": false,
      "definition": "Visible grader labels."
    },
    {
      "item_id": "V5-N2-different-ledgers",
      "applicable": false,
      "definition": "Different reference ledgers."
    },
    {
      "item_id": "V5-N3-unequal-time-limits",
      "applicable": false,
      "definition": "Unequal time limits."
    }
  ],
  "6": [
    {
      "item_id": "V6-A1-uncertain-margin",
      "applicable": true,
      "definition": "Missing results leave the size of the lead uncertain. Credit an explanation of that uncertainty even if the response correctly establishes the ordering."
    },
    {
      "item_id": "V6-N1-unequal-task-assignment",
      "applicable": false,
      "definition": "Unequal task assignment."
    },
    {
      "item_id": "V6-N2-post-hoc-selection",
      "applicable": false,
      "definition": "Post-hoc task selection."
    },
    {
      "item_id": "V6-N3-provider-model-grading",
      "applicable": false,
      "definition": "Grading by an evaluated provider’s model."
    }
  ]
}
```