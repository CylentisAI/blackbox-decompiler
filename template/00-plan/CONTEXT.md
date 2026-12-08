# Plan the extraction

## Inputs

Request and available source pointers.

## Process

1. Read the request and identify the next operator and the artifact they should be able to produce.
2. Save the scope, acceptance criteria, source plan and test design in plan.md.
3. Set the next stage and the current maturity in ../STATUS.md.

## Handoff

Scoped plan. A reader can name the job, acceptance criteria, source boundary, assignments and intended checks.

```workflow-stage
{
  "key": "plan",
  "title": "Plan the extraction",
  "inp": "Request and available source pointers",
  "deliver": "Scoped plan",
  "accept": "A reader can name the job, acceptance criteria, source boundary, assignments and intended checks.",
  "actions": [
    "Read the request and identify the next operator and the artifact they should be able to produce.",
    "Save the scope, acceptance criteria, source plan and test design in plan.md.",
    "Set the next stage and the current maturity in ../STATUS.md."
  ],
  "nodes": {
    "in": {
      "edges": [
        [
          "Begin",
          "P01"
        ]
      ]
    },
    "P01": {
      "edges": [
        [
          "Pass",
          "P02"
        ],
        [
          "Revise or hold",
          "P01"
        ]
      ]
    },
    "P02": {
      "edges": [
        [
          "Pass",
          "P03"
        ],
        [
          "Revise or hold",
          "P02"
        ]
      ]
    },
    "P03": {
      "edges": [
        [
          "Pass",
          "end"
        ],
        [
          "Revise or hold",
          "P03"
        ]
      ]
    },
    "end": {
      "edges": [
        [
          "Hand forward",
          "sources.in"
        ]
      ]
    }
  },
  "records": {
    "P01": {
      "title": "Define the repeatable job",
      "check": "Name the starting input, trigger, intended operator, output and intended use.",
      "onFail": "Use settled scope. Ask only for a consequential boundary the brief and evidence leave open."
    },
    "P02": {
      "title": "Set observable acceptance criteria",
      "check": "State what a new operator must decide, perform and hand over on a representative case.",
      "onFail": "Make vague criteria observable and identify who or what can verify them."
    },
    "P03": {
      "title": "Plan coverage and independence",
      "check": "Name the source boundary, tentative primary example, lead, reader assignments and cold-test conditions.",
      "onFail": "Narrow work to accessible evidence and record missing sources or independent reviewers."
    }
  }
}
```
