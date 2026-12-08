# Build and walk the handoffs

## Inputs

03-decisions records and 02-observations/ledger.md.

## Process

1. Choose the ICM structure that fits the job. Group stages at changes in the work product.
2. Save runnable contracts in workflow.md and the applicable workspace folders. Assemble the teaching, draw the map and walk actual sample artifacts through it.

## Handoff

Teaching, stage contracts and reusable workflow map. Each independently inspectable output has a producer, consumer, check and revision route.

```workflow-stage
{
  "key": "map",
  "title": "Build and walk the handoffs",
  "inp": "03-decisions records and 02-observations/ledger.md",
  "deliver": "Teaching, stage contracts and reusable workflow map",
  "accept": "Each independently inspectable output has a producer, consumer, check and revision route.",
  "actions": [
    "Choose the ICM structure that fits the job. Group stages at changes in the work product.",
    "Save runnable contracts in workflow.md and the applicable workspace folders. Assemble the teaching, draw the map and walk actual sample artifacts through it."
  ],
  "nodes": {
    "in": {
      "edges": [
        [
          "Begin",
          "M01"
        ]
      ]
    },
    "M01": {
      "edges": [
        [
          "Pass",
          "M02"
        ],
        [
          "Revise or hold",
          "M01"
        ]
      ]
    },
    "M02": {
      "edges": [
        [
          "Pass",
          "M03"
        ],
        [
          "Revise or hold",
          "M02"
        ]
      ]
    },
    "M03": {
      "edges": [
        [
          "Pass",
          "M04"
        ],
        [
          "Revise or hold",
          "M03"
        ]
      ]
    },
    "M04": {
      "edges": [
        [
          "Pass",
          "end"
        ],
        [
          "Revise or hold",
          "M04"
        ]
      ]
    },
    "end": {
      "edges": [
        [
          "Hand forward",
          "test.in"
        ]
      ]
    }
  },
  "records": {
    "M01": {
      "title": "Choose the structure that fits",
      "check": "Identify the real repeat unit and whether a saved prompt, pipeline, library or other ICM structure is warranted.",
      "onFail": "Simplify the structure or split genuinely different jobs with different outputs."
    },
    "M02": {
      "title": "Make each handoff usable",
      "check": "Each contract names its required inputs, working actions, produced artifact, consumer, acceptance check and return path.",
      "onFail": "Return to the source or previous producer for any missing input or branch."
    },
    "M03": {
      "title": "Give independent checks their own rows",
      "check": "The canvas exposes each independently consequential requisite in order, with a check and failure route.",
      "onFail": "Split summary rows into executable decisions or document why the stage genuinely has one indivisible check."
    },
    "M04": {
      "title": "Walk real intermediate outputs",
      "check": "Carry the worked artifacts through ordinary and relevant failure routes with the context a new operator gets.",
      "onFail": "Repair the first unsupported leap and walk the affected route again."
    }
  }
}
```
