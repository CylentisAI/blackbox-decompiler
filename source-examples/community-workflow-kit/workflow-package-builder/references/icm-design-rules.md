# ICM design rules for a workflow package

Adapted from [RinDig/icm-architect](https://github.com/RinDig/icm-architect), by Jake Van Clief, reviewed 5 September 2026. The upstream MIT notice is included in `../LICENSE-ICM.txt`. This is a focused community adaptation, not a copy of the entire upstream skill. The questionnaire, audit rubric, HTML, and packaging are this kit's application of the method.

## Start with the unit of work

Choose a saved prompt if one input, one useful instruction, and one check carry the job. It can be the right result even after a detailed interview. Do not manufacture a workspace to justify this kit.

Otherwise choose the structure that matches what exists:

- **Pipeline:** A repeatable sequence produces a deliverable each run. Use numbered working folders at the owner's natural review boundaries. One folder's output becomes the next folder's explicit input. Use a run ID so different cases cannot overwrite each other.
- **Record library:** The same client, project, person, case, or session accumulates information over time. Keep one consistently shaped folder per record and a reusable record template. A review pipeline may live inside each record. Avoid treating every update as a fresh unrelated project.
- **Knowledge bundle:** The useful output is connected knowledge. Use a small topic router and linked notes with source pointers. Do not invent a production sequence for ordinary lookup and learning. Stable instructions for maintaining the bundle live apart from its notes.
- **Umbrella:** Several genuinely different workflows share a small reference layer. Give each workflow its own router and contracts; link to shared rules rather than duplicating them. One workflow alone does not need an umbrella.
- **Context map:** The question is who does what, which information moves, and where responsibilities meet across a team or organization. Use typed cards for real teams, processes, and data sources with links between them. Do not add corporate departments to a solo practice.
- **System map:** The subject is an existing folder or repository that people or agents will edit. Map actual objects, processes, and change dependencies with source paths. A transcript alone cannot verify repository behavior; request a bounded inventory or mark the map unverified. Do not infer live implementation from an intention document.

Compose forms only when the interview demonstrates the need. Explain the chosen form in terms of the person's repeat unit, not technical fashion.

## Folder and file rules

1. One working folder has one job and explains it in its own `CONTEXT.md`.
2. A small root `AGENTS.md` routes by task. Aim under about 60 lines; put working content elsewhere. If another agent needs `CLAUDE.md`, use a pointer to the canonical router rather than a second maintained copy.
3. Numbering expresses sequence. Do not number unrelated topic folders as if they were steps.
4. Each contract names inputs, process, outputs, and the human check. Separate inputs for this run from stable reference files.
5. Put stable rules, formats, examples, and templates in `_reference/` and `_templates/`; put changing artifacts in the relevant working folder. This is the factory/product split.
6. Intermediate artifacts are readable, editable files. A person checks and corrects them before the next stage uses them. Write the specific check and the file or frontmatter field that records review; an AI-generated file existing is not proof of human approval.
7. Load the router, the current contract, and only its named inputs. Keep working context focused; the upstream guide suggests roughly 2,000–8,000 tokens for a step, not a mandate to pad short tasks.
8. Use ordinary Markdown, with YAML fields where status or type is useful, and relative links. One fact or rule has one authoritative home.
9. Make status visible in files: for example, `review_status: pending` versus `reviewed`, along with reviewer and date. Generate any index from these files if an index becomes necessary; avoid a second hand-maintained status list.
10. New runs or records begin by copying a suitable template. Keep blank templates apart from filled instances. Do not require folders or documents for work that has not been justified.

## How to write a concrete recommendation

Write all paths relative to the proposed workspace root and state that convention. Replace generic stage names with the actual job. For each path label whether it is a folder, an instruction file you supply, a per-run output, or an input/rule the owner must supply. Use a consistent placeholder such as `{run-id}` only for a value that changes on every run; explain how it is chosen.

Provide the complete root router, root context, and working-folder contracts in the package and in `starter-files.md`. Use the blank templates in `../assets/contracts/`. In a contract, write an action such as “compare each flagged amount against the cited source row” instead of “review quality.” State what happens on failure and how the next stage knows the artifact was reviewed. For a personal workflow the reviewer can simply be “you.”

Keep repeatable task instructions in a saved prompt or `skills/<task>/SKILL.md` only when reuse warrants it. Write what it does, required inputs, output shape, boundaries, an example of acceptable completion, and when to stop. Do not create a named skill for every trivial step.

## Existing folders

This kit recommends a structure; it does not migrate anything. Describe an existing location as existing only when the owner supplied or the AI inspected it. If a future user asks for migration, inventory first, inspect internal and external references, check case-insensitive destination collisions, and present the exact old-to-new map for approval. Copy and verify before considering removal. Do not archive apparently unused files without checking their consumers. Consult the upstream [reference integrity guide](https://github.com/RinDig/icm-architect/blob/main/references/reference-integrity.md) for that separate job.

## Walk test

Pretend you are an AI opening the proposal in a fresh session:

- Can the router and at most two more reads tell you where to go for the first task?
- Does the selected contract name precise working/reference inputs, a bounded action, an output path, and the person and condition for review?
- Is each promised intermediate output produced by a prior step or explicitly supplied by the owner?
- Can different runs be distinguished? Can you tell “created” from “reviewed” from files alone?
- Are repeated facts linked to one home? Is the entry file a route map rather than a wall of content?
- Can a person correct an intermediate result before it feeds the next step?
- Can the first sample be tested without assuming unverified access, rules, or tool features?

Fix the proposal when it fails. For an underspecified workflow, the honest result is a provisional recommendation and a question. ICM alone does not supply runtime queues, concurrent multi-user coordination, live integrations, or autonomous branching infrastructure. If those are actual requirements, identify the additional engineering instead of pretending a folder implements it.
