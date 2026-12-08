# Distill reusable decisions

## Inputs

02-observations/ledger.md and linked source passages.

## Process

1. Use decision-template.md per consequential decision. Record existing owner clarifications in the interview files.
2. Preserve exact source links, alternatives and unsupported limits. The lead checks overlap and assigns each observation a disposition.

## Handoff

Decision records with evidence and routes. The next operator can recognize each cue and take a supported action or a justified hold.

```workflow-stage
{
  "key": "decide",
  "title": "Distill reusable decisions",
  "inp": "02-observations/ledger.md and linked source passages",
  "deliver": "Decision records with evidence and routes",
  "accept": "The next operator can recognize each cue and take a supported action or a justified hold.",
  "actions": [
    "Use decision-template.md per consequential decision. Record existing owner clarifications in the interview files.",
    "Preserve exact source links, alternatives and unsupported limits. The lead checks overlap and assigns each observation a disposition."
  ],
  "nodes": {
    "in": {
      "edges": [
        [
          "Begin",
          "D01"
        ]
      ]
    },
    "D01": {
      "edges": [
        [
          "Pass",
          "D02"
        ],
        [
          "Revise or hold",
          "D01"
        ]
      ]
    },
    "D02": {
      "edges": [
        [
          "Pass",
          "D03"
        ],
        [
          "Revise or hold",
          "D02"
        ]
      ]
    },
    "D03": {
      "edges": [
        [
          "Pass",
          "end"
        ],
        [
          "Revise or hold",
          "D03"
        ]
      ]
    },
    "end": {
      "edges": [
        [
          "Hand forward",
          "map.in"
        ]
      ]
    }
  },
  "records": {
    "D01": {
      "title": "Find decisions that change the work",
      "check": "Keep a separate decision when a plausible alternative changes the output, next action or ability to proceed.",
      "onFail": "Put routine operations in the process, or split a compound judgment at distinct cues or consequences."
    },
    "D02": {
      "title": "Teach the cue and the next action",
      "check": "Name the visible input, criteria, route, resulting handoff and what to do if the check fails.",
      "onFail": "Retrieve supporting evidence, state a justified hold, or keep the choice open."
    },
    "D03": {
      "title": "Check what generalizes",
      "check": "Classify a rule as required, conditional, example detail or unknown using source evidence.",
      "onFail": "Remove unsupported universal rules or narrow the claim to the demonstrated case."
    }
  }
}
```
