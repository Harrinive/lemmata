# Security Policy

## Scope

`lemmata` runs local MCP servers, workspace hooks, a loopback HTTP viewer (`lemmata view`), optional SSH and Slurm commands (`lemmata-hpc`), and a VS Code extension. Security boundaries cover:

- Preventing command and option injection in SSH, `rsync`, and `sbatch` invocations.
- Confining file reads, trash restores, and VS Code URI handling to trusted workspace directories.
- Keeping local web viewers (`lemmata view`, `lemmata h5serve`) bound to loopback with CSP sandboxing on workspace files.
- Protecting gitignored scientific data files (`*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`) from accidental deletion.

## Reporting a Vulnerability

Do not open a public GitHub issue for security vulnerabilities. Report vulnerabilities privately via GitHub Security Advisories on the repository (`Security` -> `Report a vulnerability`) with reproduction steps, affected component, and version.

We aim to acknowledge reports within 5 business days and provide a fix or mitigation guidance after reproduction.

## Operational Guidance

- Keep cluster usernames, allocations, and hostnames in `~/.ssh/config` and `~/.config/lemmata/`, never in tracked repository files.
- Open only trusted workspaces when using the VS Code extension or running project hooks.
- Keep `lemmata view` and `lemmata h5serve` bound to `127.0.0.1` and use SSH port forwarding for remote access instead of exposing `0.0.0.0`.
