# Build the package from the checked account

Open ../03-decisions/interview-record.md. If the record is still a blank template or unreviewed, ask the owner to correct the read-back. If they explicitly request a provisional design, mark its gaps throughout. Keep the output in the current project's 04-workflow/package/ directory.

From the method repo, supply source-examples/community-workflow-kit/workflow-package-builder/ and use its companion 02-BUILD-MY-PACKAGE.md prompt. Give the builder the reviewed record and the linked decisions, observations and source excerpts it needs to resolve claims. Use workflow.md to trace dependencies and failed-check routes. Preserve observation IDs in the package evidence and decision IDs in the relevant steps. Keep the teaching separate from this run's choices. A step's “next” and “exception” fields should describe the actual routes, including branches.

Follow the Vault builder's audit and return its three files: workflow-audit.md, my-workflow-package.html and starter-files.md. If a saved prompt suffices, the starter instructions can be a prompt and a check. Carry unresolved assumptions into the audit. Have the owner check the package. Record the actual result in ../05-check/review.md.

For a read-only view, from the repo root run:

    python3 tools/view_workflow.py projects/<workflow>/04-workflow/package/my-workflow-package.html projects/<workflow>/04-workflow/package/workflow-view.html

After edits in the Vault interface, save the corrected HTML or export its JSON. Regenerate the view from that saved file.
