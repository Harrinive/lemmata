# Security policy

## Supported versions

| Version | Supported |
|---|---|
| `main` / `0.5.x` | Yes |
| `< 0.5.0` | No |

## Scope

Lemmata runs a local stdio MCP server (`lemmata-mcp`), workspace hooks, a loopback HTTP viewer (`lemmata view`), optional SSH and Slurm commands (`lemmata-hpc`), bounded agent research loops (`lemmata step`, `lemmata run`), and a VS Code extension. Security boundaries cover five areas.

- Preventing command and option injection in SSH, `rsync`, and `sbatch` invocations.
- Confining file reads, trash restores, and VS Code URI opens to trusted workspace directories.
- Keeping local web viewers (`lemmata view`, `lemmata h5serve`) bound to loopback with CSP sandboxing on workspace files and DNS-rebinding `Host` checks.
- Protecting human-edited or verified claims from silent overwrite on managed mutation routes, and protecting `lemmata/contracts/` and gitignored scientific data files (`*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, `*.jld2`) from silent deletion or overwrite when a native host guard is configured.
- Preventing arbitrary code execution during data inspection: `.npy` and `.npz` reads enforce `allow_pickle=False`, `inspectors/*.py` discovery uses `ast.parse` with zero execution, and clicking **Run Script** under **Custom Inspectors** runs scripts in a timeout-bounded, shell-free subprocess with a filtered environment and workspace-confined figure paths.

## Reporting a vulnerability

Do not open a public GitHub issue for security vulnerabilities. Report vulnerabilities privately via GitHub Security Advisories on the repository (**Security** > **Report a vulnerability**) with reproduction steps, affected component, and version.

We aim to acknowledge reports within 5 business days and provide a fix or mitigation guidance after reproduction.

## Operational guidance

- Keep cluster usernames, allocations, and hostnames in `~/.ssh/config` and `~/.config/lemmata/`, never in tracked repository files.
- Open only trusted workspaces when using the VS Code extension or running project hooks.
- Keep `lemmata view` and `lemmata h5serve` bound to `127.0.0.1`, and use SSH port forwarding for remote access instead of exposing `0.0.0.0`.
- Prefer `lemmata step` or `lemmata run --mode supervised` with explicit caps (`--max-cycles`, `--max-wall-seconds`) before running unattended autonomous loops.
- Review custom Python scripts under `inspectors/` before clicking **Run Script** under **Custom Inspectors** in Compute & Data, because inspector execution runs local Python code in your workspace environment.
