# Show an ICM pipeline in a node map

The sidebar represents work done with the agent in chat. Show one card per stage. Keep the blue requisite cards in order. Each uses a tick in place of a number. Pending ticks are muted and recorded ticks are highlighted. Completion comes from the saved run. Selecting a row opens a read-only explanation or the recorded understanding. Keep tutorials, worked examples and test evidence in the case files.

Follow each stage title with its requisite rows. Leave 28 px above the **Copy prompt** footer. Place the short chat instruction to the right of the button and let it wrap within the card. The interview happens there. When the requirements are met, the agent generates the handoff, records its path and regenerates the map. The generated handoff appears on the same card.

Stage cards grow to fit their rows. Keep horizontal and vertical navigation on the canvas. Draw connections in the gap between cards. When changing the layout, run `node tools/check_canvas_card_overflow.cjs path/to/workflow-map.html` with Playwright and Chrome available to check the generated map at sidebar and desktop sizes.

## Keep reusable questions independent of the run

Every reusable card title, question, criterion and route must make sense for a different valid case without rewriting it. During the chat interview, use the current case to explain the choice and ask for the decision. Store that case's scope, assumptions, agreed answers and outputs in its run files. A case view can display those answers beside the reusable question. Worked examples may name products or sources in their own labelled sections.

Before saving a change, substitute an unrelated valid case. If the question needs editing to apply, put the case-specific wording in that run and restore the reusable wording on the card.

## Files

Create a normal ICM workspace. In its root, add `workflow-map.json` as a catalogue with `title`, `status`, `key`, and ordered relative paths in `stages`. Each path points to a stage's `CONTEXT.md`. In each contract include a fenced `workflow-stage` JSON block with these fields:

- `key`, `title`, `inp`, `deliver`, `accept`. Keys are unique and contain no dots.
- `actions`, an ordered array of human-readable actions.
- An optional `description` stores a stage summary for reference. The canvas goes straight from the title to the requisites. Set `planned: true` for a proposed stage. Supply `interviewPrompt` when the copied prompt needs the case path, a specific interview sequence or planning-only instructions. Otherwise the renderer composes the prompt from the stage decisions.
- `nodes` contains `in`, `end` and the ordered requisite IDs. Each has `edges` with outcome and target pairs. Run-specific nodes can carry an `answer` and the artifact reviewed for that answer.
- `records` holds each requisite's `title` and optional `description` of the understanding it establishes. Keep the supporting prompts, actions, examples and sources with the contract. Use the short description as the modal subtext. An optional `markdown` field supplies headings, paragraphs, bullets and bold text in the read-only area underneath. A saved run answer replaces that explanatory note while keeping the title and subtext visible.

For a run, set `review` on the catalogue and add the [production verification record](#production-verification). Choose the interview mode in chat and record it there. `approved` lists the completed stage keys in order. `answers` maps decision IDs to agreed answers, observed check results or recorded inapplicable outcomes. For example, after a successful browser check and an inapplicable send-platform check, the first stage can look like this:

```json
{
  "review": {
    "mode": "auto",
    "approved": ["tool-connections"],
    "answers": {
      "T01": "Browser check passed.",
      "T02": "Sales platform is unnecessary for this simulated run."
    }
  }
}
```

Record each agreed answer against its original requisite ID. Keep previous answers attached to their own run. When the agent has produced the handoff, add an entry to the run catalogue's `outputs` keyed by stage, with its actual relative `href` and display `label`. The link appears after every requisite has a recorded answer and verified evidence and the stage is approved. Leave pending outputs out of the catalogue. Review and approval remain in chat.

The Markdown above the block is the stage contract. Save agreed answers with the current run. A run-specific contract can be its canonical record. Keep the reusable contract free of answers from individual runs. Keep instructional claims, questions only the absent instructor can answer, and new owner decisions distinguishable.

Generate from the fork root:

```sh
python3 scripts/workflow_canvas.py path/to/workspace/workflow-map.json
```

This writes `workflow-map.html` beside the catalogue. Open it at sidebar width, check the stage outputs and outcomes, and link the rendered map. Update the contract or run record before regenerating. In a staged run, discuss the current stage in chat, record its outcomes, and show any work that needs review.

## Live run progress

Set the run catalogue's `progress_file` to a relative JSON path such as `run-progress.json`. Initialise the file before rendering. An example:

```json
{"summary":"Script ready · next: hero reference","nodes":{"script1":{"state":"done","note":"Selected script saved in the run."},"hero1":{"state":"ready","note":"Generate the neutral reference from the approved prompt."}}}
```

Use the actual decision IDs. Omitted nodes are pending. Set `working` while a real operation is underway, `attention` for a warning or a specific question, and `done` once the node's check passes. Put the result, missing input or failure in `note`. Keep the summary current. Save each transition atomically (temporary file then rename). At resume, reconcile stale working markers with the actual job. Execution status and stage review approvals have distinct records. The served canvas checks the file every 2.5 seconds and updates cards in place; a file opened directly shows the snapshot from its last render.

## Production verification

Every new run catalogue must include `verification: {"evidence": {}}` before work begins. A reusable planning catalogue can use the same field with an empty evidence object to check its stage design. Every stage needs independently actionable rows. Use `singleRequisiteReason` at stage level only if one indivisible check accounts for the entire stage. Give each record a `check` that describes what to observe and a pass criterion, plus an `onFail` action. Add `inapplicableWhen` only for genuinely conditional checks.

Keep the review answers as the record of decisions. Record verification separately by requisite ID:

```json
{
  "verification": {
    "evidence": {
      "M02": {
        "result": "pass",
        "observation": "Reviewed clip v3 at normal speed. The puppet lifts the bar from the floor to hip height and the disconnected cord stays on the mat.",
        "href": "review/motion-v3.md",
        "sha256": "<SHA-256 of review/motion-v3.md>"
      }
    }
  }
}
```

In the evidence file, identify the exact artifact version, the reviewer and the observed result. For a conditional check, `result: "inapplicable"` is accepted only when the record defines `inapplicableWhen` and the saved observation explains how it applies. A failed check stays at `attention`. Regenerate the map after recording new verification so a live progress update can show the verified tick.

To complete a stage, record each answer and its verification, set any saved progress entries to `done`, approve the stage in order and add the actual handoff to `outputs`. A local output needs a `sha256` matching the inspected file. A hosted output needs an HTTPS link and a `revision` identifying the version verified in the local evidence. Obtain local checksums with `shasum -a 256 <file>` on macOS or `sha256sum <file>` on Linux. When a reviewed file changes, recheck the new revision and any downstream work it invalidates before updating the evidence and checksums.

Before calling any run complete, execute:

```sh
python3 scripts/workflow_canvas.py --verify-run path/to/run-map.json
```

The command rejects missing or stale evidence, missing or changed handoffs, incomplete stages and run records without verification. It checks the records and revisions. Review the artifact itself to determine whether it meets the criteria.

Existing historical run catalogues can still be rendered with `--legacy-review`. The map identifies them as unchecked historical evidence. That flag cannot be combined with production verification. Add verification to an existing catalogue when resuming its run.
