"""Measurement + diagnostic instruments for BugginBaby runs (read-only over the persisted store).

These tools IMPORT and CALL the pipeline's bar functions read-only (for the offline confirm dry-run) but
never modify them; they add no pipeline behavior. Kept out of the `bugginbaby` package on purpose: they are
analysis tooling, not part of the contained runtime, and the pipeline never imports them.
"""
