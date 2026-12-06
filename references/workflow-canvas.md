# Show an ICM pipeline in a node map

The canvas is a generated view. Each stage contains blue cards for the decisions to complete. In a reusable map, a card opens a dialog with a concrete question. In a staged run, the map displays the decisions for the whole current stage and the review happens in chat. Use `context` for a short note directly beneath the question. Start with what the answer changes, such as the evidence to collect or the next action. Add a worked example when it makes that connection easier to see. Keep run answers in their own field. Stage actions, handoff, worked output, evidence and routes are available under Lesson and routes. Agreed answers and reviewed artifacts belong to the run. The map reads them when regenerated.

## Keep reusable questions independent of the run

Every reusable card title, question, criterion and route must make sense for a different valid case without rewriting it. During the chat interview, use the current case to explain the choice and ask for the decision. Store that case's scope, assumptions, agreed answers and outputs in its run files. A case view can display those answers beside the reusable question. Worked examples may name products or sources in their own labelled sections.

Before saving a change, substitute an unrelated valid case. If the question needs editing to apply, put the case-specific wording in that run and restore the reusable wording on the card.

## Files

Create a normal ICM workspace. In its root, add `workflow-map.json` as a catalogue with `title`, `status`, `key`, and ordered relative paths in `stages`. Each path points to a stage's `CONTEXT.md`. In each contract include a fenced `workflow-stage` JSON block with these fields:

- `key`, `title`, `inp`, `deliver`, `accept`. Keys are unique and contain no dots.
- `actions`, an ordered array of human-readable actions.
- Optional `artifact`, with a workspace-relative `href`, a `label` and optional `image: true` for an inline preview.
- `nodes`, with `in`, `end`, and decision IDs. Each node has `edges`, an array of `[outcome, target]` pairs. Targets are local IDs or `stage-key.node-id`. Optional `answer` is an actual agreed answer or an observed answer when reporting a source replay. Attribute an observed answer explicitly. Optional node `artifact` puts the work beside that decision.
- `records`, keyed by the decision IDs. Include `title`, optional `prompt`, `how`, optional `example`, optional `context` (visible subtext explaining why the answer matters that replaces the pop-up stage label and reference controls), optional `lesson` (a workspace-relative tutorial URL including its section anchor), optional workspace-relative `link`, and optional `source` pairs of label and path or URL.

For a staged run, set optional `review` on the catalogue. `mode` is `auto` (agent brings recommendations) or `human` (owner supplies answers). The mode toggle writes the current preference to the preview URL as `?mode=auto` or `?mode=human`. Record the chosen mode in the run catalogue when continuing that run. `approved` lists the completed stage keys in order. `answers` maps decision IDs to agreed answers, observed check results or recorded inapplicable outcomes. For example, after a successful browser check and an inapplicable send-platform check, the first stage can look like this:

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

Use the stage and decision IDs from the workflow. Show the current stage's decision cards together and discuss them in chat. The run view initially shows every decision for inspection. The Lock stages checkbox restores staged visibility and saves that view choice in the URL. Locked stages then show full-size grey cards without placeholder text or interaction. The visibility preference does not change run approvals. Save approvals and answers with the run. When the last prerequisite is met, mark the stage complete and regenerate to unlock the next stage in the same turn. Keep inapplicable tools on the list with the reason they are unnecessary for the run.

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
