---
name: blackbox-decompiler
description: Decompile opaque domains into formally verified, executable instruments instead of surface AI summaries. Use when reverse-engineering a competitor or elite operator (ad libraries, hidden funnels, DOM/JS/CAPI plumbing, job specs, ledger diffs, before/after edits), cracking an unfamiliar industry vertical (1-3 star review leaks vs 5-star wins, tenders, job bottlenecks, compliance traps), converting a frontier ML paper (NeurIPS, ICLR, arXiv) and its ablation tables into runnable code, or extracting a reusable decision workflow from course content or an expert demonstration.
---

# Blackbox Decompiler

Decompile opaque worlds into formally verified, executable instruments rather than tourist-level AI summaries. Use the bundled zero-dependency Python 3.11+ engine (`engine/`) for exhaust-driven reverse engineering, or the structured distillation contracts below when working from a course or recorded expert demonstration.

## Four Decompilation Modes

1. **Operator Decompiler (`funnel_binary` + `ops_binary`):** Deconstruct a competitor, elite operator, or live business via economic/behavioral exhaust — Meta Ad Library longevity cohorts, hidden paid funnel DOM/JS/CAPI plumbing, job specs, ledger diffs, and `before.*` / `after.*` human corrections.
2. **Vertical Decompiler (`vertical_binary`):** Crack an unfamiliar industry from the outside — 1–3★ review complaint leaks vs 5★ wins, procurement/tender awards & margin spreads, job-ad manual bottleneck roles & incumbent software stacks, and statutory compliance traps.
3. **Paper → Weapon Decompiler (`paper_binary`):** Strip academic padding from NeurIPS / ICLR / arXiv papers — separate load-bearing ablation gains from cosmetic math theatre (`ablation_negligible_theatre`), extract hidden assumptions & failure boundaries, and audit reproducibility.
4. **Course & Expert Demonstration Distillation (`course_binary` + `template/`):** Recover reusable decision workflows from structured courses, recorded lessons, or worked demonstrations.

## Four-Stage Anti-Slop Protocol (`engine/`)

1. **Hunt Exhaust, Not Brochures (`ingest`):** Capture raw artifacts where reality leaks and hash every file on disk (SHA-256).
2. **Force Differential Contrast (`xref` + `verify`):** Link cues to win-vs-loss, before-vs-after, or with-vs-without ablation deltas. Unresolved contradictions automatically downgrade certificates to `ABSTAIN`.
3. **Reviewer-2 Adversarial Falsifier (`falsify`):** Kill tourist/brochure platitudes, vacuous counterexamples, and cosmetic math-theatre claims (`KILLED_SLOP`), downgrade zero-contrast cheerleading (`ABSTAIN_NO_CONTRAST`), and enforce **Gate 5 (Causal-Bridge & Observed-Outcome Guard)** (`ABSTAIN_CAUSAL_LEAP`) — blocking cross-domain causal leaps (`CAUSAL_LEAP`, e.g., claiming an outreach pitch converts using only vertical tender/review wins) and unobserved speculative `before`/`after` prose hypotheses (`UNOBSERVED_HYPOTHESIS`). Every rejected or abstained claim stays permanently visible in the **Slop-Kill Ledger**.
4. **Feynman Executable Compile (`replay` → `optimize` → `compile`):** Prove understanding by compiling surviving `PROVEN` invariants into a runnable zero-dependency `evaluator.py`, locked regression suite, portable `SKILL.md`, and dark-mode interactive `rea-canvas.html`.

```sh
# Full end-to-end pipeline (pruning Reviewer-2 killed slop & compiling best Pareto candidate)
python -m engine run-all <case_dir> --prune-slop --apply-best
```

Or invoke stages independently:
- `python -m engine ingest <case_dir>` — Run pluggable binary decompilers (`funnel_binary`, `ops_binary`, `course_binary`, `vertical_binary`, `paper_binary`).
- `python -m engine xref <case_dir>` — Build cross-reference index (`out/xref_report.json`) and surface actor/rule contradictions and orphan decisions.
- `python -m engine verify <case_dir>` — Audit live SHA-256 hashes, obligations, and counterexample checks (`out/certificates.json`).
- `python -m engine falsify <case_dir>` — Run Reviewer-2 Slop Killer & Gate 5 Causal-Bridge Audit (`out/falsification_report.json`; pass `--no-write` for read-only diagnostics) and populate the Slop-Kill Ledger.
- `python -m engine replay <case_dir>` — Execute blind historical shadow replay (`out/replay_report.json`) with structured `actionable_trace` diagnostics.
- `python -m engine optimize <case_dir>` — Run deterministic Pareto trace optimizer (`out/pareto_report.json`; optional `DSPyGEPABackend` when `dspy` is installed).
- `python -m engine compile <case_dir>` — Emit `compiled/evaluator.py`, `compiled/test_replay_regression.py`, `compiled/skill/SKILL.md` + `decision_contract.json`, and `compiled/rea-canvas.html`.

Always store private client, partner, or competitor teardowns outside the repository or inside gitignored `cases/` / `private/` directories (never commit private data).

---

## Course & Expert Demonstration Workflow Recovery (Mode 4)

When distilling a structured course, archive, or recorded expert demonstration, resolve the following files from the installed skill directory. Read the [distillation pipeline](references/distill-workflow.md), [case router](template/AGENTS.md), [decision criteria](README.md#what-counts-as-a-decision) and the relevant parts of the [recording-to-tutorial method](references/recorded-workflows.md). The templates, canvas renderer and guidance ship together. Keep new cases in the user's chosen project directory.

1. Start or resume the local case using the repo template. Begin with the [planning contract](template/00-plan/CONTEXT.md) and save the case's extraction plan before reading the selected module in full. Advance through the numbered contracts using their named handoffs. At discovery show the case canvas with its actual maturity. Open the client’s preview panel (the right panel in Codex) or provide the local HTML file when the client has no panel. If scope is unclear, ask what the user wants to accomplish from start to finish and wait before choosing lessons. Carry settled answers forward.
2. For a structured course, apply the [lesson-by-lesson recovery procedure](references/recorded-workflows.md#recover-an-existing-course-tutorial). Read and independently check every lesson in the selected module. Select evidence for that job. Replay a complete worked example chronologically. Save the cue, alternatives, action, revision and usable output with timestamp or artifact references. Distinguish observation, inference and missing evidence.
3. Use the checked lesson records as the worked walkthrough and link the existing course tutorial wherever it teaches the task. Write standalone guidance for the uncovered portions or when the user requests a new tutorial. Teach how to recognise a choice, act on it and check the handoff. Include fresh practice material. Use the guide's templates.
4. Derive stage contracts and cards from the tutorial. A decision earns a card when plausible answers change the work, the route or the hold. State what settles it and what leaves it. Put routine operations in the process. Link each consequential choice back to its teaching passage.
5. Apply the guide’s independent pause and cold-case checks. Preserve inputs, actual handoffs, first unsupported guesses, repairs and retests. Show the tutorial and test evidence alongside the updated sidebar map. Claim only the maturity the case records support.

When reporting progress, link the artifacts that establish it. If a check is pending, record the gap and continue any available extraction work. When the owner supplies a brief and asks to run it, switch to [production in the selected mode](references/recorded-workflows.md#run-the-recovered-workflow). Put the tool connection check first. Read the [production quality standard](references/production-quality.md) before any run. In auto mode continue through revisions and a verified final deliverable within the granted scope. Apply the same criteria in demo, pilot and one-shot modes. Run the production verification command before reporting completion.

Conduct the interview in chat. The sidebar shows blue requisite cards, recorded ticks and read-only explanations. Use a single copy-prompt CTA per stage. Generate and link the run handoff when its requisites are met. Keep worksheet editors and research navigation out of the map.

Render the map using the bundled [canvas instructions](references/workflow-canvas.md). Run the renderer from the installed skill directory with the absolute path to the case catalogue. Use a separate run catalogue for staged review.

During a run, update the canvas at the moment each decision changes. Mark working when starting the operation, done after verifying its result, and needs attention when a check fails or owner input is required. Put the specific issue or question on the card and ask it in chat when needed. Clear the spinner on completion, failure or pause. Record delivered prompts separately from generated and reviewed media. Follow the live progress format in the canvas instructions.
