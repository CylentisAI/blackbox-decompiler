# Verifier-Guided Abstention for Structured Extraction (VGASE — Synthetic ML Fixture)

Code repository: https://github.com/example-research/vgase-bench (evaluated over 5 random seeds, +/- 0.4% std across real-world enterprise invoice & contract traces).

## Core Algorithm
1. Parse candidate extraction output against a deterministic typed JSON schema gate.
2. Verify every cited source span hash against immutable source bytes on disk.
3. Abstain to human review whenever verifier confidence margin falls below tau or any span hash mismatches.

## Assumptions & Limitations
- Assumes target output schema is explicitly versioned before inference; degrades when downstream column semantics shift silently.
- Fails when optical OCR noise corrupts line-item digits upstream of the span verifier.
- Limitation: requires deterministic access to raw source bytes; does not handle closed-API summaries without source spans.
