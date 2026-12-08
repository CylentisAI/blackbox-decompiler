# Blackbox Decompiler (`blackbox-decompiler`)

Decompile opaque businesses, unfamiliar industries, frontier ML papers, and expert courses into formally verified, executable workflows instead of surface AI summaries. Built on top of the upstream [workflow-extraction-method](https://github.com/hamish-things/workflow-extraction-method) course-distillation kit and extended with a zero-dependency Python 3.11+ **Anti-Slop Reverse-Engineering Engine** (`engine/`).

## Install as an agent skill

Clone this repository into your agent's skills directory under the folder name `blackbox-decompiler`. For example, from that directory run:

```sh
git clone https://github.com/CylentisAI/blackbox-decompiler.git blackbox-decompiler
```

You can also download the repository, name the extracted folder `blackbox-decompiler`, and give it to an agent that can read Markdown. Open [SKILL.md](SKILL.md) as its entry point. All method files resolve within this folder. Supply a local working directory for each case. Rendering the optional read-only stage map requires Python 3. The recorded workflow guide, its templates and canvas renderer are adapted from ICM Architect under its [MIT license](licenses/icm-architect.txt).

**Start with one question. Where does the expert notice something that changes what they choose, make, check, or do next?** Find the passage, work out which part of the choice would apply next time, and test whether another person could use it. The finished product is a set of linked decisions someone can follow on a new case.

[Open the repository map](STRUCTURE.md) · [Vault starter kit](source-examples/community-workflow-kit/00-START-HERE.md)

## Use it with a course

Ask “I have this course. Recover the workflow the instructor teaches and show me the canvas.” Supply the course and the result you want to produce. The skill checks coverage, reads each selected lesson alongside its visuals and resources, checks the lesson records against the originals, and maps the decisions and handoffs. Existing course tutorials remain the teaching reference.

When you are ready, ask “Run this brief through the workflow in auto mode.” The run starts with tool checks, shows progress on the canvas, carries verified outputs forward and follows repair branches when checks fail. It ends with a local deliverable you can inspect. Human mode lets you make the consequential choices as you go. [Read the production procedure](references/recorded-workflows.md#run-the-recovered-workflow).

## From a named job to a tested workflow

Discover the job and deliverable, reconstruct a worked case in order, then identify stages by the intermediate outputs someone can inspect and revise. Extract the decisions that change each output. A final acceptance check alone leaves the production method undiscovered. Use the [case instructions](template/AGENTS.md) for the maturity rules and the [blind pause test](template/05-check/review.md) to check whether an operator can make a defensible next move. Keep owner approval separate.

Use one stage card with blue requisite cards, agent-recorded ticks and a prompt to copy into chat. Click a row to read the recorded understanding. Generate the document from the chat record when the requisites are met. Discuss the decision in chat, record the agreed answer, apply it, and show what changed. This loop applies from scope and source coverage through the final artifact. The [case run record](template/04-workflow/run.md) saves the decision and the version the owner accepted.

Start a new extraction with the [distillation pipeline](references/distill-workflow.md) and the [planning contract](template/00-plan/CONTEXT.md). All production modes follow the [production quality standard](references/production-quality.md). The [canvas verification command](references/workflow-canvas.md#production-verification) checks requisites, evidence and the selected handoffs.

## What counts as a decision?

A decision is a question the work must settle where two plausible answers would change the output, the next action, or whether the work can continue. A reviewer deciding “ready” or “revise” qualifies when there is a real check and a specific consequence. The expert might demonstrate only one answer. Record what you saw and mark the alternative or reason unknown until there is evidence for it.

**Illustration.** Imagine an instructor says, “If the draft gives a number, check it against the source. If you can’t find it, send the draft back.” The reusable decision is **“Is the number supported well enough to keep?”** The inputs are the draft and its source. The criterion is whether the source supports that number. The outputs are a supported number or a request for correction. Opening the document is an action within this check. The number used in today's draft belongs to that case.

Use three tests when deciding whether to keep a separate decision:

1. **What could change?** Name two possible outcomes and what would happen differently. If there is only one routine action, keep it as a step under the relevant decision.
2. **What guides the choice?** Identify the cue, criterion, constraint, or person whose judgment settles it. Show where the expert supplied it. A gap here gives us an interview question.
3. **What leaves the decision?** Name the answer, approved artifact, change request or handoff that another step can use. Two questions with different checks or downstream consequences may deserve separate records.

Facts, tools, templates, and routine actions can still be essential. Save them as inputs, references or steps. Keep the decision list short enough that each entry earns its place.

## How an extraction moves through the folders

| Folder in a new extraction | What you do | Ready to move on when |
|---|---|---|
| [01 · Sources](template/01-sources/coverage.md) | Name the output the expert teaches someone to produce. Inventory the transcripts, written lessons and attachments. | Every source has an address and a coverage status. Missing material is visible. |
| [02 · Observations](template/02-observations/ledger.md) | Read a complete worked example. Capture moments when the expert chooses, revises, rejects, stops, or checks something. | Each observation points to a passage and records what actually happened. |
| [03 · Decisions](template/03-decisions/decision-template.md) | Turn one observation at a time into a reusable question. Compare other examples and ask the expert about uncertain reasoning. | Each proposed decision has evidence, a consequence, and a review status. Similar observations are linked. |
| [04 · Workflow](template/04-workflow/workflow.md) | Arrange reviewed decisions by what their outputs enable. Include routine steps, branches, and the route back after a failed check. | A reader can trace how a starting input becomes the intended output. |
| [05 · Check](template/05-check/review.md) | Check originals for omissions, blind-test each consequential pause, then walk the handoffs on an unfamiliar case. | The reader can explain each consequential choice or identify the exact open question and its owner. |

## How to use it

For a new extraction, copy the [blank project](template) to a folder named for the workflow. Open that copy and ask the agent to follow its [instructions](template/AGENTS.md). It records its work in the copy. Give each new expert workflow its own copy. Keep the blank template clear of case answers.

The Chrome extension can supply source packages for the first folder. A progress UI can read the saved status, decisions and open questions. The method works from those files, so closing the chat or changing the UI preserves the work.

The [ICM baseline](https://github.com/RinDig/icm-architect/tree/8bc2f5610d3843b3ffa31a142effe6b6337fef3c) supplies the small entry file, scoped reads, stage handoffs and checks. Our animation pilot and classroom review informed the decision definition, omission check and test on a fresh case.

---

## REA + NeurIPS Anti-Slop Reverse-Engineering Engine (`engine/`)

In addition to the manual and agent-guided course distillation workflow above, this fork includes a zero-dependency Python 3.11+ **Anti-Slop Reverse-Engineering Engine** (`engine/`) that treats opaque businesses, unfamiliar industries, frontier ML papers, and course archives like binaries to decompile, cross-reference, falsify, replay, Pareto-optimize, and compile into runnable deliverables.

### Architecture

1. **Five Pluggable Binary Decompiler Adapters (`engine/adapters/`)**
   - `funnel_binary` *(Operator Mode)*: Decompiles Meta Ad Library longevity cohorts (active vs inactive polarity, qualifier/CTA/hook patterns, video hook timestamps `0-3s`, `3-15s`, `15-45s`) and landing page DOM/JS friction (nav links, forms, JS Calendly/Cal.com embeds, escape hatches, proof markers).
   - `ops_binary` *(Operator Mode)*: Decompiles operational transcripts/emails, CSV/TSV ledgers (margin variance, policy exceptions), and `before.*` / `after.*` revision pairs (structural diffs surfacing tacit human corrections).
   - `vertical_binary` *(Vertical Mode)*: Decompiles unfamiliar industries from raw economic exhaust — 1–3★ review complaint leaks vs 5★ wins, procurement/tender awards & margin spreads, job-ad manual bottleneck specs & incumbent software stacks, and statutory compliance traps.
   - `paper_binary` *(Paper → Weapon Mode)*: Decompiles NeurIPS / ICLR / arXiv papers & ablation tables — separates load-bearing algorithmic gains (`ablation_load_bearing`) from cosmetic math theatre (`ablation_negligible_theatre`), extracts hidden assumptions/limitations, and audits reproducibility.
   - `course_binary` *(Course Mode)*: Bridges `course-extractor` packages, lesson Markdown/JSON, and WebVTT/SRT captions into the canonical `SourceArtifact` + `Observation` schema.
2. **Cross-Reference & Contradiction Engine (`engine/xref.py`)**
   - Links `cues -> observations -> decision_nodes -> outcomes`, computes outcome lift, and flags actor conflicts, rule/revision conflicts, and orphan decisions.
3. **Formal Claim-Obligation-Certificate Verifier (`engine/certificates.py`)**
   - Audits every `DecisionNode` against live files on disk via SHA-256 tamper verification, checks non-empty `obligation` and `counterexample_check`, and automatically downgrades any node with unresolved Xref contradictions from `PROVEN` to `ABSTAIN`.
4. **Reviewer-2 Adversarial Falsifier / Slop Killer (`engine/falsifier.py`)**
   - Mechanically kills tourist/brochure platitudes, vacuous counterexamples, and negligible-ablation math theatre (`KILLED_SLOP`), downgrades single-polarity zero-contrast claims (`ABSTAIN_NO_CONTRAST`), enforces **Gate 5: Causal-Bridge & Observed-Outcome Guard** (`ABSTAIN_CAUSAL_LEAP` — blocking both cross-domain causal leaps `CAUSAL_LEAP` where a channel/conversion claim cites wins only from another domain, and unobserved speculative `before`/`after` prose hypotheses `UNOBSERVED_HYPOTHESIS`), flags survivorship bias when `confounder_check` is missing, and emits a permanent **Slop-Kill Ledger** rendered on `rea-canvas.html` and compiled `SKILL.md`. Passing `--prune-slop` excises killed nodes and stitches surviving routing before replay and compilation.
5. **Historical Shadow Replay & Diff Harness (`engine/replay.py`)**
   - Evaluates a `DecisionGraph` blind on `replay_cases.json` (never guessing on missing fields, non-`PROVEN` certificates, or falsified nodes) and produces structured `actionable_trace` diagnostics for every mismatch.
6. **Pluggable Pareto Trace Optimizer (`engine/optimizer.py`)**
   - Built-in deterministic offline `ParetoTraceOptimizer` mutates thresholds, predicates, and abstention boundaries from `actionable_trace` failures and computes the non-dominated Pareto frontier over `(accuracy ↑, false_positive_rate ↓, complexity ↓)`.
   - Optional `DSPyGEPABackend` hook wires `dspy.GEPA` reflection when `dspy` and an API key are installed.
7. **Pluggable Multi-Target Compilers (`engine/compilers/`)**
   - `evaluator`: Emits standalone zero-dependency `compiled/evaluator.py` + locked `compiled/test_replay_regression.py`.
   - `skill`: Emits portable `compiled/skill/SKILL.md` + `compiled/skill/decision_contract.json` (including `counter_seam` levers and the Slop-Kill Ledger).
   - `canvas`: Emits a dark-mode interactive `compiled/rea-canvas.html` telemetry viewer with live certificate filters, Xref contradictions, Reviewer-2 Slop-Kill Ledger, Replay Trace drilldown, and Pareto Frontier table.

### Quickstart CLI

Run the full pipeline end-to-end across all four bundled synthetic fixtures:

```sh
python -m engine run-all examples/synthetic-funnel-binary --apply-best
python -m engine run-all examples/synthetic-ops-binary --apply-best
python -m engine run-all examples/synthetic-vertical-binary --prune-slop --apply-best
python -m engine run-all examples/synthetic-paper-binary --prune-slop --apply-best
```

Or run individual stages:

```sh
python -m engine ingest <case_dir>
python -m engine xref <case_dir>
python -m engine verify <case_dir>
python -m engine falsify <case_dir>
python -m engine replay <case_dir>
python -m engine optimize <case_dir>
python -m engine compile <case_dir>
```

Keep private client or competitor extractions inside `cases/` or `private/` (both strictly `.gitignore`d so real client data is never committed).

### Running Tests

```sh
python -m unittest discover -s tests -v
```

