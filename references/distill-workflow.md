# Distill a reusable workflow

Use this pipeline when a course, recording, interview or worked example needs to become instructions another operator can use. The deliverable is a source-linked workflow with usable stage handoffs and evidence of what it can handle. A production run using that workflow starts from its own brief and records its results in its own run.

## Where the instructions live

- The root [AGENTS.md](../AGENTS.md) routes the task. The [blackbox-decompiler skill](../SKILL.md) is the entry point for binary decompilation, courses, and demonstrations.
- The six numbered folders in [the case template](../template/) contain the extraction contracts. Open the current folder's `CONTEXT.md` and its named inputs. Use the [recording and teaching method](recorded-workflows.md) for techniques the contract calls for.
- Copy the template once per distinct extraction. Save changing work in that copy. Start with the [extraction plan](../template/00-plan/plan.md). Record current state in [STATUS.md](../template/STATUS.md). Keep expert material, reconstructed guidance, observed run choices and tests linked in their own records.
- The [production quality standard](production-quality.md) governs any execution of the recovered workflow, including a one-shot. The [canvas guide](workflow-canvas.md) governs checklist and evidence records. Render the [distillation catalogue](../template/distillation-map.json) with `python3 scripts/workflow_canvas.py template/distillation-map.json` to inspect the extraction workflow itself. The map produced in stage 04 describes the recovered job.

## Choose the work structure and reviewers

Start with the repeat unit. In ICM, an extraction is a pipeline when successive steps hand forward different work products. The result may be a single saved prompt, a pipeline, a library of records, a knowledge bundle or another structure that fits what people actually do. Use the [ICM design rules](../source-examples/community-workflow-kit/workflow-package-builder/references/icm-design-rules.md) when choosing that structure. Keep the root router short and put repeatable working instructions in the stage that uses them.

Make one lead responsible for the plan, the joined trace, conflict resolution and the final package. Choose independent work only where it adds coverage or protects the review:

- **Source readers** can work in parallel on distinct source ranges after the plan sets the scope. Give each reader the same output format and their bounded source packet. The lead reconciles overlaps and follows artifacts across lesson or recording boundaries.
- **An omissions reviewer** reads the originals and records independent observations before seeing the lead's extraction. Compare the two accounts after that first pass. Keep unresolved conflicts tied to the specific decision they affect.
- **A cold operator** receives the frozen workflow and a new case at the designated cutoff. Withhold the worked solution, lead's rationale, later-stage outputs and evaluator notes. A reviewer who already saw the intended solution can do a walkthrough. Record actual independence before claiming cold evidence.
- **A production reviewer** gets the promised result and acceptance criteria, then inspects the actual finished artifact in its intended use. A person or separate agent can do this where useful and authorized. Record any review that remains untested.

Give each delegate a short packet with its task, permitted inputs, output path, check and return condition. Assign separate output files when delegates work concurrently. The lead records how their outputs were combined and which version passed. Use independent operators or subagents where authorized and available. A small single-source extraction may need one lead and one fresh check. Continue source work when an independent reviewer is unavailable and report the missing check. Group together choices that depend on one another. Parallel production work uses one frozen brief and one set of creative or technical decisions where consistency matters.

## Run boundaries

A scoped extraction can be **Discovered**, **Mapped**, or **Walk-tested** according to the evidence in the [review contract](../template/05-check/CONTEXT.md). Record that separately from the quality of any production example and the owner's release approval. If a production one-shot is requested, use the artifact criteria from the case brief, test the necessary tool capabilities, and continue through revision and full-artifact review within the granted scope. Record defaults and decisions in the run. Route genuine missing evidence, access or permission to the specific affected step.
