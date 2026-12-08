# Select and inventory sources

## Inputs

00-plan/plan.md and original inputs.

## Process

1. Create exact source locators in coverage.md and group related recordings, notes and attachments.
2. For a course, cover the selected module and follow the installed skill’s lesson recovery procedure.
3. Pass the primary and any justified supporting examples to 02-observations.

## Handoff

Source coverage and a primary worked case. The selected primary example supports the intended job or records an explicit evidence boundary.

```workflow-stage
{
  "key": "sources",
  "title": "Select and inventory sources",
  "inp": "00-plan/plan.md and original inputs",
  "deliver": "Source coverage and a primary worked case",
  "accept": "The selected primary example supports the intended job or records an explicit evidence boundary.",
  "actions": [
    "Create exact source locators in coverage.md and group related recordings, notes and attachments.",
    "For a course, cover the selected module and follow the installed skill’s lesson recovery procedure.",
    "Pass the primary and any justified supporting examples to 02-observations."
  ],
  "nodes": {
    "in": {
      "edges": [
        [
          "Begin",
          "S01"
        ]
      ]
    },
    "S01": {
      "edges": [
        [
          "Pass",
          "S02"
        ],
        [
          "Revise or hold",
          "S01"
        ]
      ]
    },
    "S02": {
      "edges": [
        [
          "Pass",
          "S03"
        ],
        [
          "Revise or hold",
          "S02"
        ]
      ]
    },
    "S03": {
      "edges": [
        [
          "Pass",
          "end"
        ],
        [
          "Revise or hold",
          "S03"
        ]
      ]
    },
    "end": {
      "edges": [
        [
          "Hand forward",
          "observe.in"
        ]
      ]
    }
  },
  "records": {
    "S01": {
      "title": "Confirm access and scope",
      "check": "Open the originals and record each required member, range or attachment with an access result.",
      "onFail": "Try supported recovery and record what the unavailable source could affect."
    },
    "S02": {
      "title": "Select the strongest worked case",
      "check": "Find an example that exposes an input, the operator's choices and revisions, and a usable output.",
      "onFail": "Use a documented partial reconstruction when stronger evidence is unavailable and preserve its limitations."
    },
    "S03": {
      "title": "Assign supplemental sources by gap",
      "check": "Give each extra lesson, example or interview passage a named missing choice or handoff to resolve.",
      "onFail": "Remove out-of-scope material from the work packet or record the unresolved gap."
    }
  }
}
```
