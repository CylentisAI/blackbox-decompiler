# The workflow extraction repo

The [distillation pipeline](references/distill-workflow.md) turns source material into reviewed instructions by passing a plan, source inventory, worked trace, decision records and stage handoffs through validation.

```text
workflow-extraction-method/
├── README.md                         What counts as a decision
├── AGENTS.md                         Where an agent starts
├── STRUCTURE.md                      This map
├── source-examples/
│   ├── community-workflow-kit/       Original Vault kit
│   │   ├── 00-START-HERE.md
│   │   ├── 01-INTERVIEW-PROMPT.md    Ask an expert about a real case
│   │   ├── 02-BUILD-MY-PACKAGE.md    Give the checked account to the builder
│   │   └── workflow-package-builder/
│   │       ├── SKILL.md              Audit the account and design the package
│   │       ├── references/           ICM design rules and package data guide
│   │       └── assets/               Editable HTML and blank agent/stage contracts
│   └── example/                      Original Harbor Studio worked example
├── template/                         Copy once per extraction
│   ├── AGENTS.md                     Instructions for the reader
│   ├── STATUS.md                     Current stage and next action
│   ├── distillation-map.json         Reusable map of the extraction pipeline
│   ├── 00-plan/                      Scope, acceptance criteria, coverage and test plan
│   ├── 01-sources/coverage.md        Which transcripts and attachments were read?
│   ├── 02-observations/ledger.md     What did the expert actually say or do?
│   ├── 03-decisions/
│   │   ├── decision-template.md      One copy per consequential choice
│   │   ├── interview.md              Questions, answers and corrections
│   │   └── interview-record.md       Reviewed account handed to the Vault builder
│   ├── 04-workflow/
│   │   ├── workflow.md               Stage records, outputs and revision routes
│   │   ├── run.md                    Chat answers and reviewed artifacts
│   │   └── BUILD.md                  Run the builder and save its outputs
│   └── 05-check/review.md            Blind pauses, handoff test and owner decision
└── tools/view_workflow.py            Read-only view of a saved Vault package
```

## Follow one decision through the system

1. **Source → observation.** Save the passage and what happened. [Observation ledger](template/02-observations/ledger.md)
2. **Observation → reusable decision.** Record the question, cues, alternatives, result and evidence. Mark inferred reasoning and ask about what is missing. [Decision record](template/03-decisions/decision-template.md)
3. **Decisions → corrected account.** Read it back to the owner. Save their corrections and which choices remain theirs. [Vault handoff](template/03-decisions/interview-record.md)
4. **Account → workflow package.** Use the original builder to produce an audit, editable HTML package, and starter instructions. The read-only viewer uses the same saved package data. [Build instructions](template/04-workflow/BUILD.md)

A new case lives under `projects/<workflow>/`, copied from `template/`. Every numbered folder has a `CONTEXT.md` contract. Start at `00-plan/CONTEXT.md`; use the current contract and its named inputs thereafter. Its sources, filled decision records, interviews and generated packages stay in that case. The method and viewer are shared. The template and map are ready for owner review.
