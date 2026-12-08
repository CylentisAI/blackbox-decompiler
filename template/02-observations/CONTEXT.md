# Reconstruct the worked case

## Inputs

01-sources/coverage.md and scoped originals.

## Process

1. Replay the source in order and populate ledger.md before generalizing advice.
2. Reconcile reader accounts at changes in inputs and outputs. Keep contradictory or incomplete evidence visible.

## Handoff

Chronological worked trace. The trace follows actual inputs, decisions, revisions and outputs with exact evidence locators.

```workflow-stage
{
  "key": "observe",
  "title": "Reconstruct the worked case",
  "inp": "01-sources/coverage.md and scoped originals",
  "deliver": "Chronological worked trace",
  "accept": "The trace follows actual inputs, decisions, revisions and outputs with exact evidence locators.",
  "actions": [
    "Replay the source in order and populate ledger.md before generalizing advice.",
    "Reconcile reader accounts at changes in inputs and outputs. Keep contradictory or incomplete evidence visible."
  ],
  "nodes": {
    "in": {
      "edges": [
        [
          "Begin",
          "O01"
        ]
      ]
    },
    "O01": {
      "edges": [
        [
          "Pass",
          "O02"
        ],
        [
          "Revise or hold",
          "O01"
        ]
      ]
    },
    "O02": {
      "edges": [
        [
          "Pass",
          "O03"
        ],
        [
          "Revise or hold",
          "O02"
        ]
      ]
    },
    "O03": {
      "edges": [
        [
          "Pass",
          "end"
        ],
        [
          "Revise or hold",
          "O03"
        ]
      ]
    },
    "end": {
      "edges": [
        [
          "Hand forward",
          "decide.in"
        ]
      ]
    }
  },
  "records": {
    "O01": {
      "title": "Capture the state before each choice",
      "check": "For each consequential passage record available inputs, cue, action and any visible alternatives.",
      "onFail": "Reopen the original at the decision boundary and label the unsupported part as unknown."
    },
    "O02": {
      "title": "Follow the revisions and handoffs",
      "check": "Trace an attempt into a result, a repair, or a hold, then identify the next actual consumer.",
      "onFail": "Check adjacent source material and preserve any missing or reconstructed handoff explicitly."
    },
    "O03": {
      "title": "Separate observation from interpretation",
      "check": "Distinguish stated reasoning, a demonstrated choice, an inferred rationale and absent evidence.",
      "onFail": "Resolve with a stronger passage or mark the uncertainty for the decisions stage."
    }
  }
}
```
