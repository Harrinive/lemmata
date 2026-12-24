# Implementation evidence archive

Read [HANDOFF.md](../HANDOFF.md) for the final revision, completed checks, and remaining loop closure. [The implementation report](../hillclimb-report.md) maps the original audit findings to repairs and limits.

Reports retain their original worktree paths and revision identifiers. Files under `probes/` are archived diagnostic sources, not part of the package test suite. Their import-origin assertions deliberately identify the checkout tested; adapt only provenance and unique output paths when replaying. Original failure expectations or captures must not be overwritten.

The archive includes failed intermediate gates as well as accepted results. The corresponding reports identify superseded fixture errors, the prompt baseline re-capture, and corrected commands. A filename alone is not evidence of acceptance. The manifest records each original source path and archived file size.

The current code is committed; this audit directory remains local and untracked. No release or public readiness claim follows from these artifacts.
