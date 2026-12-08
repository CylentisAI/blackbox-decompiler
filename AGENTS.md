# Workflow extraction method

For a method review, open STRUCTURE.md and README.md. Work on the reusable method here. Keep case evidence and generated packages in separate projects.

For course content or a recorded demonstration, start with [SKILL.md](SKILL.md) and its source-recovery and production instructions. The [production quality standard](references/production-quality.md) applies to every run, including demos, pilots and one-shots.

For a new extraction, follow the [distillation pipeline](references/distill-workflow.md). Copy `template/` into `projects/<workflow>/` and follow the copy's `AGENTS.md` and current stage contract. The Vault kit in source-examples/community-workflow-kit/ supplies the interview prompt, builder instructions, contracts and editable package. The transcript route supplies a reviewed interview-record.md for that builder.

When reporting a named or newly discovered workflow, present its maturity, stages and decisions in the sidebar as the supplied animation-pilot canvas in template/04-workflow/workflow-map.html. Follow the “Show the workflow” instructions in template/AGENTS.md, including for projects copied before this requirement was added.

Use “Run each decision and review in chat” in template/AGENTS.md throughout extraction and production. Keep accepted answers and artifacts in the case.

For a completed package, tools/view_workflow.py generates a read-only preview from the Vault package data. The copy returned by the Vault builder is the source for the view.
