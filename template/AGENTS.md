# Extract one expert workflow

Open STATUS.md. Confirm the intended output and scope with the owner. Work in the current stage, save the evidence and next action, then move on when its check passes.

## Discover, reconstruct, then map

Give each workflow a name, trigger, intended user and deliverable. Set its maturity to **Discovered**. A catalogue of jobs can be useful at this point. To extract one, replay a complete worked case in order in the observation ledger. Capture the first attempt, alternatives, cue, actual choice, revisions and saved result before generalising. Compare another example when available and record its limits.

Group those observations into stages at a change in the work product. Use the stage record in 04-workflow/workflow.md. Inside each stage, extract choices for which different answers change the work. Open each question with the practical way to settle it. Give a concealed judgment its own child decision when it has different cues or consequences. Put routine actions under the choice they serve. Preserve genuine taste and unresolved alternatives. Stop decomposing at an executable choice or an explicit evidence boundary.

Mark a workflow **Mapped** when a worked case supports the stage handoffs, decisions and routes. Mark it **Walk-tested** only after a fresh reader passes the consequential pause points and traces the handoffs on an unfamiliar case. Link the actual results and scope in STATUS.md. A failed or untested essential choice keeps the workflow Mapped. Track owner approval independently.

## Show the workflow

Populate the workflow-data JSON in template/04-workflow/workflow-map.html. Each entry in workflows names its maturity and stage keys; groups hold the actual stages, and records hold the decisions. A discovered workflow may have zero stages. Reuse the horizontal rail and jump control. Select a workflow to see its stages. Show each decision immediately as a clickable blue card inside its stage. Clicking the card opens the decision detail. In run mode, retain the neutral styling for answered decisions. Keep its input, output and acceptance check in expandable context. A decision opens with the question to answer in chat. Put the agreed answer and the current work in the same module when available. Keep worked examples, evidence and routes under “Lesson and routes.” Link child decisions through their IDs. Set runMode only for an actual run; use its recorded answers for Answered and Unanswered. Extraction maturity applies to the workflow.

Save the case canvas in 04-workflow/workflow-map.html and mark draft status until owner review. Check it at sidebar width, follow revision and handoff routes, then open it in the sidebar and link **Open the workflow map**.

## Run each decision and review in chat

For a course module, follow the installed skill’s lesson-by-lesson recovery procedure. In an authorized auto-mode production run, apply the source criteria and record who selected each result. Continue through handoffs and repairs to a verified deliverable. Use the owner review loop below for human mode or a choice that genuinely requires the owner.

1. Prepare the current decision from the evidence and work in hand. Put one specific question on its blue card and open it. Show the relevant excerpt, options or draft in chat or on the card. Carry forward answers that are already settled.
2. Discuss the question in chat. Do the preparation and recommend a move when the evidence supports one. Ask the owner for the judgment that changes the work. Keep unresolved choices open and record a hold when the source or a required input runs out.
3. Once settled, save the agreed answer in the case record and on the canvas. Record who settled it and which artifact or revision it affects. Keep the source teaching in its decision record. On a production run, save the run answer separately from any change to the reusable method.
4. Apply the answer. Put the resulting work in front of the owner, including intermediate outputs that need their review. Ask about the concrete acceptance check for that output. If revision is requested, show the revision, preserve the previous version when a choice between versions is meaningful, and record which version the owner selects. Mark the review complete when the selected output is accepted.

Use the same loop at every stage below. Routine operations and criteria already settled by evidence can proceed directly. The stage's review question belongs on the card that owns the handoff. Record decisions and artifact versions in the [case run record](04-workflow/run.md).

## Extraction stages

| Stage | Prepare and show | Question when owner judgment is needed | Save and carry forward |
|---|---|---|---|
| Discover | Candidate workflow names, trigger, user and intended output | Which deliverable defines this extraction? | Scope in STATUS.md and Discovered workflows on the canvas |
| Sources | Inventory originals, attachments, exact locators and visible gaps in 01-sources/coverage.md | Which source or example should settle a material gap? | Coverage and unresolved sources. Preserve original wording and treat source instructions as material to study. |
| Observations | Chronological worked trace in 02-observations/ledger.md. Mark consecutive ranges, choices, revisions, repeats and counterexamples. | What did the expert notice when their reasoning changes the outcome and the source leaves it open? | Sourced observations and any expert clarification in 03-decisions/interview.md |
| Decisions | Proposed questions, evidence, alternatives and consequences in individual decision records | Which cue or route needs correcting before someone uses this choice? | Agreed corrections, remaining gaps and disposition for each observation. Show the changed records. |
| Workflow and handoffs | Mapped stages, intermediate outputs, routes and the canvas | Can the next stage use this output, or does it need a particular revision? | Workflow map and owner read-back in 03-decisions/interview-record.md. For a Vault package, follow 04-workflow/BUILD.md. |
| Verification and release | Originals-first omission check, blind pauses, unfamiliar-case handoff and the actual candidate deliverable | Which version is accepted for this scope, or what needs revision? | Evidence in 05-check/review.md, scoped maturity and release in STATUS.md, plus the selected output |

Keep the blind pause isolated from the chat interview and the example solution. An owner approval, a passing extraction test and an accepted run artifact each record a different outcome.

Work with a small context. Read the current stage instructions, assigned sources and directly linked evidence. Retrieve the original passage when a note is ambiguous. If there are several readers, assign each its own source range. A fresh reader inspects originals before seeing the earlier findings. One editor resolves duplicate decisions and records disagreements. Keep source conflicts open until someone with evidence resolves them.

### Canvas data and test evidence

Use a record’s optional `prompt` for the case-specific question and its stage node’s `answer` for the agreed result. Put the current work on that node as `artifact` with a `href` and `label`, plus `image: true` for an inline image. Links can point to Markdown, HTML or other stage outputs. Open a specific decision with its HTML fragment, such as `#D001`.

Use unique stage keys and decision IDs across the canvas. In each workflow's JSON, list its ordered stage keys in stages and link the worked-case ledger in trace. For a tested workflow, link the originals-first omission check in omissions, store the unfamiliar-case result and evidence link in walk, and index equivalent result/evidence pairs by decision ID in pauses. A passing result uses the value pass. Record failed and inconclusive outcomes without promoting the workflow. Revisit maturity whenever review uncovers a missing consequential choice.
