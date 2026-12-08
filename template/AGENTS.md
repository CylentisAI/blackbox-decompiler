# Extract one expert workflow

Open [STATUS.md](STATUS.md), then the current numbered folder's `CONTEXT.md` and its named inputs. Start a new extraction in [00-plan](00-plan/CONTEXT.md). Carry already-set scope forward. Work in the current stage, save the evidence and next action, then move on when its check passes.

## Discover, reconstruct, then map

Give each workflow a name, trigger, intended user and deliverable. Set its maturity to **Discovered**. A catalogue of jobs can be useful at this point. To extract one, replay a complete worked case in order in the observation ledger. Capture the first attempt, alternatives, cue, actual choice, revisions and saved result before generalising. Compare another example when available and record its limits.

Group those observations into stages at a change in the work product. Use the stage record in 04-workflow/workflow.md. Inside each stage, extract choices for which different answers change the work. Open each question with the practical way to settle it. Give a concealed judgment its own child decision when it has different cues or consequences. Put routine actions under the choice they serve. Preserve genuine taste and unresolved alternatives. Stop decomposing at an executable choice or an explicit evidence boundary.

Mark a workflow **Mapped** when a worked case supports the stage handoffs, decisions and routes. Mark it **Walk-tested** only after a fresh reader passes the consequential pause points and traces the handoffs on an unfamiliar case. Link the actual results and scope in STATUS.md. A failed or untested essential choice keeps the workflow Mapped. Track owner approval independently.

## Show the workflow

Show a horizontal stage map with blue requisite cards and read-only completion ticks. Put one Copy prompt button beneath the rows and a short instruction to paste it into the adjacent chat. Let a row open the recorded understanding or, while pending, a brief explanation of what the interview will establish. The agent asks questions in chat and updates the run record. Generate the handoff after the requisites are addressed. Put its link on the same stage card. Keep tutorials, evidence and test results in the case files. Use the canvas guide bundled with the standalone skill.

Save the case canvas in 04-workflow/workflow-map.html, check it at sidebar width, then open it in the right panel. Report scoped extraction maturity separately from run completion and owner approval.

## Run each decision and review in chat

For a course module, follow the installed skill’s lesson-by-lesson recovery procedure. In every run mode, use the installed skill’s production quality standard. Write observable acceptance criteria before production. Give each independent judgment or check its own requisite with a failure route. Verify the selected artifact against those criteria, preserve evidence on the run and pass the production verification command before reporting completion. In an authorized auto-mode production run, apply the source criteria and record who selected each result. Continue through handoffs and repairs to a verified deliverable. Use the owner review loop below for human mode or a choice that genuinely requires the owner.

1. Prepare the current decision from the evidence and work in hand. Put one specific question on its blue card and open it. Show the relevant excerpt, options or draft in chat or on the card. Carry forward answers that are already settled.
2. Discuss the question in chat. Do the preparation and recommend a move when the evidence supports one. Ask the owner for the judgment that changes the work. Keep unresolved choices open and record a hold when the source or a required input runs out.
3. Once settled, save the agreed answer in the case record and on the canvas. Record who settled it and which artifact or revision it affects. Keep the source teaching in its decision record. On a production run, save the run answer separately from any change to the reusable method.
4. Apply the answer. Put the resulting work in front of the owner, including intermediate outputs that need their review. Ask about the concrete acceptance check for that output. If revision is requested, show the revision, preserve the previous version when a choice between versions is meaningful, and record which version the owner selects. Mark the review complete when the selected output is accepted.

Use the same loop at every stage below. Routine operations and criteria already settled by evidence can proceed directly. The stage's review question belongs on the card that owns the handoff. Record decisions and artifact versions in the [case run record](04-workflow/run.md).

## Extraction stage contracts

| Stage | Contract | First handoff |
|---|---|---|
| Plan | [00-plan](00-plan/CONTEXT.md) | [Extraction plan](00-plan/plan.md) |
| Sources | [01-sources](01-sources/CONTEXT.md) | [Coverage and worked case](01-sources/coverage.md) |
| Observations | [02-observations](02-observations/CONTEXT.md) | [Chronological worked trace](02-observations/ledger.md) |
| Decisions | [03-decisions](03-decisions/CONTEXT.md) | [Reusable decision records](03-decisions/decision-template.md) |
| Workflow | [04-workflow](04-workflow/CONTEXT.md) | [Stage handoffs and checks](04-workflow/workflow.md) |
| Test and review | [05-check](05-check/CONTEXT.md) | [Evidence and unresolved checks](05-check/review.md) |

Keep the blind pause isolated from the chat interview and the example solution. An owner approval, a passing extraction test and an accepted run artifact each record a different outcome. Use the installed skill's distillation pipeline for scope and independent work allocation.

### Canvas data and test evidence

Use a record’s optional `prompt` for the case-specific question and its stage node’s `answer` for the agreed result. Put the current work on that node as `artifact` with a `href` and `label`, plus `image: true` for an inline image. Links can point to Markdown, HTML or other stage outputs. Open a specific decision with its HTML fragment, such as `#D001`.

Use unique stage keys and decision IDs across the canvas. In each workflow's JSON, list its ordered stage keys in stages and link the worked-case ledger in trace. For a tested workflow, link the originals-first omission check in omissions, store the unfamiliar-case result and evidence link in walk, and index equivalent result/evidence pairs by decision ID in pauses. A passing result uses the value pass. Record failed and inconclusive outcomes without promoting the workflow. Revisit maturity whenever review uncovers a missing consequential choice.
