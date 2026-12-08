# Test cold and record maturity

## Inputs

04-workflow contracts, original sources and frozen test packets.

## Process

1. Record review in review.md. Use the originals-first, blind-pause and unfamiliar-case procedures from the recording-to-workflow method.
2. Repair by returning to the earliest affected contract. Retest using fresh or unseen evidence where the result depends on independence.
3. Update ../STATUS.md with the selected version, scope and remaining gaps. Record any production run separately.

## Handoff

Reviewed package and scoped maturity. Independent evidence supports the maturity claimed, with failed or missing checks visible.

```workflow-stage
{
  "key": "test",
  "title": "Test cold and record maturity",
  "inp": "04-workflow contracts, original sources and frozen test packets",
  "deliver": "Reviewed package and scoped maturity",
  "accept": "Independent evidence supports the maturity claimed, with failed or missing checks visible.",
  "actions": [
    "Record review in review.md. Use the originals-first, blind-pause and unfamiliar-case procedures from the recording-to-workflow method.",
    "Repair by returning to the earliest affected contract. Retest using fresh or unseen evidence where the result depends on independence.",
    "Update ../STATUS.md with the selected version, scope and remaining gaps. Record any production run separately."
  ],
  "nodes": {
    "in": {
      "edges": [
        [
          "Begin",
          "V01"
        ]
      ]
    },
    "V01": {
      "edges": [
        [
          "Pass",
          "V02"
        ],
        [
          "Revise or hold",
          "V01"
        ]
      ]
    },
    "V02": {
      "edges": [
        [
          "Pass",
          "V03"
        ],
        [
          "Revise or hold",
          "V02"
        ]
      ]
    },
    "V03": {
      "edges": [
        [
          "Pass",
          "V04"
        ],
        [
          "Revise or hold",
          "V03"
        ]
      ]
    },
    "V04": {
      "edges": [
        [
          "Pass",
          "end"
        ],
        [
          "Revise or hold",
          "V04"
        ]
      ]
    },
    "end": {
      "edges": []
    }
  },
  "records": {
    "V01": {
      "title": "Check for source omissions",
      "check": "The independent reviewer records observations from the originals before comparing the extraction.",
      "onFail": "Repair an unsupported or missed decision and log any source area still awaiting independent review."
    },
    "V02": {
      "title": "Test the consequential pauses",
      "check": "A fresh reader identifies the cue and takes a defensible action or hold from a frozen before-state.",
      "onFail": "Repair the diagnostic and retest with a fresh reader or unseen case."
    },
    "V03": {
      "title": "Test the unfamiliar handoffs",
      "check": "A fresh operator runs the frozen instructions on a new case and records usable handoffs and the first guess.",
      "onFail": "Repair the first failed dependency, branch or check. Record the retest and untested variation."
    },
    "V04": {
      "title": "Record exactly what passed",
      "check": "Distinguish a Discovered or Mapped workflow from a Walk-tested one, an accepted artifact and owner release approval.",
      "onFail": "Keep a failed or untested requirement visible and report only the maturity earned."
    }
  }
}
```
