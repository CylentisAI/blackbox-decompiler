# Your Workflow, Written Down

A guided interview and a reusable builder that turn one piece of your work into a clear, editable workflow package. For business owners, consultants, subject matter experts, creators, teams, and people organizing their own work. No previous workshop or ICM experience is needed.

## 1. Let your AI interview you

Open `01-INTERVIEW-PROMPT.md`. Paste its contents into your AI chat, or upload the file and say: **“Follow this interview prompt. Begin with the first question.”**

Choose one workflow. Answer in rough words or by voice; you do not need to write polished answers. The AI asks one question at a time, follows up on vague answers, and checks its understanding with you. You can say **“pause and save”**, **“go deeper”**, or **“finish with what we have.”** There is no fixed time limit; the detail depends on the work.

At the end, correct its read-back and save the resulting `interview-record.md`. If it cannot create a download, copy the Markdown it returns into a text file with that name. You can also save the original chat for your own reference. Remove names, client details, or other information you do not want to share with your AI service.

## 2. Give the builder your interview

The easiest route in an AI that can read local folders: give it the `workflow-package-builder/` folder and your `interview-record.md`, then use the message in `02-BUILD-MY-PACKAGE.md`.

In an upload-based chat, attach these files individually if your AI cannot open folders or ZIP files:

- Your `interview-record.md`.
- `workflow-package-builder/SKILL.md`.
- Both Markdown files in `workflow-package-builder/references/`.
- `workflow-package-builder/assets/workflow-package.html`.
- The three Markdown templates in `workflow-package-builder/assets/contracts/`.

Then paste the message in `02-BUILD-MY-PACKAGE.md`. Installation is optional. If your AI supports folder-based skills, `workflow-package-builder/` is the skill folder; otherwise, these files work as ordinary uploaded instructions. The interview prompt also works by itself.

## 3. Read it, correct it, try it

The builder returns `my-workflow-package.html`, an audit, and starter instructions. Open the HTML in a browser. It includes your workflow, inputs and outputs, evidence for value, human decisions, obstacles, an ICM folder recommendation, working prompts, and a first test.

Use **Edit package**, correct the text, then **Download my copy** before closing. Edits are held in the open page; they are not automatically saved to disk. **Download Markdown** gives you an AI-readable copy of the same content. **Download data** is useful when asking the builder to update the package. The HTML template loads no remote assets and sends no data, but uploading any file to an AI is governed by that service.

Take your corrected copy back to your AI with this message:

> Read my corrected workflow package. Say the workflow back in five lines and name the decisions I keep. Identify the biggest unresolved assumption and ask the one question that would settle it. Then wait. Once I have checked your understanding, help me try the first slice on a completed example whose answer I can check.

The recommended folders are a proposal. The AI should build only the smallest useful starting point when you ask it to. If your AI cannot create files, the builder will give you their contents to save; a polished HTML file needs an AI that can edit and return an HTML artifact.

## What is ICM?

Interpretable Context Methodology uses ordinary folders and readable files to give an AI the right context for each step. A small entry file explains where to go; each working folder explains its inputs, job, output, and human check. Stable rules and templates stay separate from each run's work. This kit adapts [Jake Van Clief's ICM architect skill](https://github.com/RinDig/icm-architect) into a guided community workflow.

`COMMUNITY-DESCRIPTION.md` contains the two paragraphs you can use when sharing the kit.
