# Filling the blank HTML package

Read this when building or revising `my-workflow-package.html`. The asset is a complete offline HTML document. It renders one JSON object, allows text corrections, and exports those corrections to HTML, Markdown, or JSON. No library installation or web server is needed by the recipient.

## Editing contract

1. Copy `../assets/workflow-package.html` to the requested output location. Preserve the blank original.
2. Locate `<script id="WORKFLOW_DATA" type="application/json">`. Parse and replace its JSON content only. Use the existing object keys. Keep `version` as `"1.0"`.
3. All leaf values are strings. Do not supply nested arrays where a text field is expected. Each array starts with a blank shape for you to expand, replace, or remove. Repeat rows to match the actual evidence, not an arbitrary minimum. Keep the five value categories and state which lack evidence.
4. Unknown substantive fields should say `NOT FOUND — [specific missing fact or needed question]`. Use `Not applicable — [reason]` for established non-applicability. Empty strings are for the distributed blank asset or optional identity details, not a way to hide gaps in a finished package.
5. Use plain text, line breaks, and full Markdown inside document/prompt body fields. Do not put HTML tags or Markdown link syntax in ordinary fields; ordinary fields render as text. Plain source IDs and paths are sufficient.
6. Serialize valid JSON, escape every `<` as `\u003c`, and replace only the matched data block. A literal `</script>` inside a source excerpt can otherwise terminate the block. The renderer displays values as text and does not execute embedded markup.
7. Include all top-level objects even for a small proposal. For a saved prompt, `workspace.documents` can be `[]`; show only useful saved files in `workspace.tree`, without invented stages. Leave genuinely absent findings as `[]` and explain the absence in the audit where material.
8. Keep the rendered file self-contained. Do not add tracking, remote fonts, library CDNs, uploads, model API calls, or real company information to the template.

## What goes where

### `meta` and `overview`

`meta`: `title` is the workflow name; `owner` and `role` are optional; `date` is the actual preparation date. `status` might be “Draft for your review” or “Provisional draft.” `readiness` explains readiness for a package or trial, not a claim that a system is built. `reviewNote` distinguishes what the owner reviewed in the interview from this new proposal, which remains unreviewed until they check it.

`overview`: `sentence` covers inputs → actual work → output and recipient. `outcome` names why it matters. `primaryValue` is the supported hypothesis, or “Not yet established.” `strongestNumber` reproduces the best baseline with units, period, and scope; `numberSource` supplies evidence and whether it was measured or estimated. `retainedDecision` summarizes the judgment detailed in `judgment`.

### `steps[]`

One row per actual meaningful step, including important human waits/checks. Keys:

- `id`, `name`, `current`: a stable step ID, short action name, and what happens today.
- `actor`, `tool`, `input`, `output`, `next`: the current actor, tool, input, output, and next destination.
- `exception`, `check`, `evidence`: rework or branching, current check, and source IDs.
- `proposedMode`, `proposed`, `reason`: future ownership (human, human checks AI, deterministic tool, or unchanged), future action, and why plus conditions/checks. These render in the separate proposed-split section.

The visual map derives from these same rows, so it cannot silently add steps. Proposed new checks or artifacts belong in the proposal and contracts, with their rationale, not as invented current steps. If the order branches, describe the branch and return in `next`/`exception`; the simple map is the main sequence, not an executable dependency graph.

### `inputs[]` and `outputs[]`

Input keys: `name`, `origin`, `format`, `fields`, `arrival`, `owner`, `access`, `sensitivity`, `proposedAccess`, `dependency`, `evidence`. Capture how data arrives now, what access is actually established, sharing restrictions, the proposed route, and its prerequisites. A described file shape is not an inspected file. An available export may be enough for the first trial.

Output keys: `name`, `format`, `recipient`, `use`, `acceptance`, `evidence`. Give the actual acceptance condition, not “high quality.” A recipient may be the owner themselves.

### `value`

`initialGuess`, `hypothesis`, `why`: distinguish the initial guess from the supported value hypothesis.

`points[]`: `name`, `evidenceStatus`, `evidence`. Keep Capacity, Cost avoided, Revenue, Throughput, and Risk. Use “measured,” “owner estimate,” “mentioned,” “no evidence yet,” or “not applicable” with explanation and evidence IDs. Do not use decorative confidence scores.

`formula`, `calculation`, `caveat`: show the calculation, status as measured versus scenario, and all limits. When essential inputs are absent, write “Not yet calculable” and explain. Hypothetical improvements are scenarios, not observed savings.

`inputs[]`: `name`, `value`, `unit`, `period`, `scope`, `basis`, `source`. `basis` is measured / owner estimate / explicit scenario assumption / unknown. Include time spent checking, fixing, and maintaining a proposed process where relevant. Show setup cost separately. Carry units through the formula. Use the same scope and period; do not count both team hours and per-person hours twice.

`measures[]`: `metric`, `baseline`, `method`, `owner`, `period`, `success`. Success thresholds not given by the owner must be labeled proposed. A personal workflow may use a simple per-run tally. Reclaimed time is capacity until actual spending is avoided; an increase in opportunity is not guaranteed revenue.

### `judgment` and `barriers[]`

`judgment`: `decision`, `signals`, `rule`, `stop`, `action`, `authority`, `distrust`, `evidence`. Preserve the person's actual cues and authority. Label a drafted rule and leave unknown thresholds unresolved. The owner's final decision is never implicitly delegated.

Barrier keys: `name`, `detail`, `decision`, `why`, `dependency`, `owner`. Each recommendation has a reason and names what needs to be true first. Empty barrier lists are acceptable; explain in the audit whether none were identified or discovery was incomplete.

### `workspace`

`form`, `reason`, `repeatUnit`, `capabilities`: name the chosen ICM form or saved prompt, justify it, identify the unit, and say which capabilities are needed or unverified. Explain how the person will supply this run's inputs without assuming tools can read their filesystem.

`tree[]`: `path`, `role`, `purpose`, `status`. Paths use forward slashes relative to the proposed root; include directories and meaningful files. A file's status should distinguish supplied instruction content, a proposed output, an existing source (if confirmed), or “owner must supply.” Do not claim these paths exist merely because they appear in the table.

`documents[]`: `path`, `body`. Supply full contents for the root `AGENTS.md`, root `CONTEXT.md`, and each working-folder contract shown. Reference and template folders also need a short purpose/context if recommended. Use `../assets/contracts/` as starters. Resolve paths consistently from the workspace root. Specify `{run-id}` and review markers. Do not bury rules in routers; place stable rules in their own files when available, otherwise list their required contents as owner-supplied. Include these same documents in `starter-files.md` as a generated export of this content; update them together on revision.

`prompts[]`: `name`, `when`, `text`. Include at least one fully usable prompt if the evidence supports one. It names inputs, source constraints, output path/format, the NOT FOUND rule, and the review condition. Describe the required human-supplied sample and rules. It must stop when a missing rule makes execution unsafe or meaningless. Do not supply a runnable-looking prompt for an unknown workflow; mark the blocker instead.

`desk`: `files`, `instruction`, `check`, `distrust`, `handoff`. These are the five-line handover: material, task, verification, unresolved trust, and whether another person could run it, with the reason if not yet.

### `build`

`slice`, `why`, `done`: the smallest first attempt and its acceptance condition.

`prepare[]`: `item`, `detail`, `owner`. Name sample fields, rule definitions, permissions if actually needed, or a decision to settle. Do not request live secrets.

`tests[]`: `name`, `input`, `expected`, `manualCheck`, `passRule`, `status`. Prefer a completed real case; a synthetic example must be labeled. Test normal output, missing/conflicting inputs, and an exception when established. `status` starts as “Proposed; not run.” Never turn expected results into recorded outcomes.

`onlyYou`: definitions and judgment rules the owner must explain.

`next[]`: `when`, `action`. Use a small feasible sequence consistent with the person's constraints. Do not promise dates or outcomes they have not agreed to.

### `questions[]` and `evidence`

Question keys: `question`, `why`, `blocks`, `owner`, `answer`. Distinguish discovery/design blockers from access needed only for later implementation. Answer fields are editable and should initially be blank or honestly unknown, not answered on the owner's behalf.

`evidence.confidence` and `reason`: a plain-language assessment of evidence quality and gaps, not a claim of independent verification or numerical certainty.

`quotes[]`: `text`, `source`. Verbatim owner excerpts only; omit this list if none are appropriate. Never quote an AI recap as the owner.

`sources[]`: `id`, `label`, `locator`, `kind`. Include referenced interview evidence IDs with the person's answer or faithful paraphrase in `label`, topic/turn/file location in `locator`, and the basis in `kind` (“owner answer, paraphrased,” “owner correction,” or “inspected document,” for example). This keeps the package useful in a fresh chat. Do not include private local machine paths or other learners' details.

`assumptions[]`: `claim`, `why`, `resolve`. Include every design-relevant assumption. A proposed action is a recommendation; its unverified dependency is an assumption.

`conflicts[]`: `issue`, `sources`, `resolution`. Preserve conflicting accounts until resolved by evidence or the owner. A corrected prior number can be documented as superseded without being used in the current calculation.

## Corrections and handoff

The owner can edit any existing text field in the browser. This changes the embedded data and all downloads, including full prompt and contract text. Clicking Finish editing refreshes derived headings and the workflow map. Adding or removing rows requires the builder to edit the JSON; browser editing deliberately changes text only.

Edits are not written to disk automatically and do not use browser storage. Download the HTML before closing; Markdown/data downloads also preserve content, but only the HTML reopens as the designed page. Print expands the contract panels. The blank original remains reusable.

If an owner changes workflow facts, numbers, or rules, re-audit dependent recommendations and calculations from the corrected data. Browser editing is a correction surface, not a live calculator or an approval record. Change status/readiness/review notes only to reflect an explicit review, and regenerate `starter-files.md` from the revised documents and prompts to prevent drift.
