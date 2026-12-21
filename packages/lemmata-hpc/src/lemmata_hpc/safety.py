"""Container command quoting and physics-aware Slurm `sbatch` pre-flight safety linting.

Mitigates `ksterx/srunx` Bug 2 (unquoted Apptainer/Pyxis container fields) and implements a
`clusterpilot`-inspired physics `sbatch` linter catching missing resource directives, late
`#SBATCH` lines, dangerous `rm -rf`, unquoted shell variables, and `$HOME` cache quota pitfalls.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, Field

_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SSH_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.@:-]*$")


def validate_ssh_target(target: str) -> str:
    """Validate an SSH alias or hostname, blocking leading-dash option injection and metacharacters."""
    clean = str(target).strip()
    if not clean or clean.startswith("-") or not _SSH_TARGET_RE.fullmatch(clean):
        raise ValueError(
            f"Unsafe SSH target {target!r}: must start with an alphanumeric character and "
            "contain only hostname/alias characters (no leading '-' or shell metacharacters)."
        )
    return clean
SAFE_REMOTE_ENV_VARS: frozenset[str] = frozenset({"HOME", "USER", "SCRATCH"})
_SAFE_BRACED_REMOTE_VAR_RE = re.compile(r"^\$\{(HOME|USER|SCRATCH)\}")
_SAFE_PLAIN_REMOTE_VAR_RE = re.compile(r"^\$(HOME|USER|SCRATCH)(?![A-Za-z0-9_])")
_REMOTE_PATH_FORBIDDEN_FRAGMENTS: tuple[str, ...] = (
    "\x00",
    "\n",
    "\r",
    ";",
    "|",
    "&",
    "`",
    "$(",
    ">",
    "<",
    '"',
    "'",
    "\\",
)
_FORBIDDEN_SHELL_FRAGMENTS: tuple[str, ...] = (
    "\x00",
    "\n",
    "\r",
    ";",
    "|",
    "&",
    "`",
    "$(",
    "${",
    ">",
    "<",
)
_SLURM_TIME_RE = re.compile(
    r"^(?:\d+|\d+:\d{2}|\d+:\d{2}:\d{2}|\d+-\d{1,2}|\d+-\d{1,2}:\d{2}|\d+-\d{1,2}:\d{2}:\d{2})$"
)
_SLURM_MEM_RE = re.compile(r"^\d+(?:\.\d+)?(?:[KMGTkmgt][Bb]?)?$")
_SBATCH_LINE_RE = re.compile(r"^#SBATCH\s+(.+)$")

_PYTHON_OR_SCIENTIFIC_TOOLS_RE = re.compile(
    r"\b(python3?|pytest|uv|pip3?|conda|mamba|julia|torchrun|mpirun|srun|jax|matplotlib|numba)\b"
)
_HOME_CACHE_ENV_VARS: tuple[str, ...] = (
    "XDG_CACHE_HOME",
    "MPLCONFIGDIR",
    "UV_CACHE_DIR",
    "PIP_CACHE_DIR",
    "JULIA_DEPOT_PATH",
    "HF_HOME",
    "NUMBA_CACHE_DIR",
    "CONDA_PKGS_DIRS",
    "TMPDIR",
)
_DANGEROUS_RM_TARGETS: tuple[str, ...] = (
    "/",
    "/*",
    "~",
    "~/",
    "$HOME",
    "${HOME}",
    "$SCRATCH",
    "${SCRATCH}",
    "*",
    "..",
    ".",
)
_PROTECTED_BINARY_PATTERNS: tuple[str, ...] = (".h5", ".hdf5", ".npz", ".zarr", ".ckpt", ".jld2")


class ContainerValidationError(ValueError):
    """Raised when Apptainer/Pyxis container fields fail validation or contain injection tokens."""


class QuotedContainerSpec(BaseModel):
    """Validated and shell-quoted Apptainer or Pyxis container specification."""

    runtime: Literal["apptainer", "pyxis"]
    image: str
    quoted_image: str
    mounts: list[str] = Field(default_factory=list)
    quoted_mounts: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    quoted_env: dict[str, str] = Field(default_factory=dict)
    workdir: str | None = None
    quoted_workdir: str | None = None
    argv: list[str] = Field(default_factory=list)
    shell_command: str = ""


def _reject_shell_injection(value: str, *, field_name: str, allow_leading_dash: bool = False) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContainerValidationError(f"Container {field_name} must be a non-empty string")
    if not allow_leading_dash and value.lstrip().startswith("-"):
        raise ContainerValidationError(
            f"Container {field_name} must not start with '-' (option injection): {value!r}"
        )
    for bad in _FORBIDDEN_SHELL_FRAGMENTS:
        if bad in value:
            raise ContainerValidationError(
                f"Forbidden shell metacharacter {bad!r} in container {field_name}: {value!r}"
            )
    return value


def _validate_mount(mount: str) -> str:
    _reject_shell_injection(mount, field_name="mount")
    if "," in mount:
        raise ContainerValidationError(
            f"Comma not permitted inside individual container mount spec: {mount!r}"
        )
    parts = mount.split(":")
    if len(parts) not in (2, 3):
        raise ContainerValidationError(
            f"Container mount must have 'src:dst' or 'src:dst:mode' form: {mount!r}"
        )
    src, dst = parts[0].strip(), parts[1].strip()
    if not src or not dst:
        raise ContainerValidationError(f"Empty source or destination in mount: {mount!r}")
    for segment in (src, dst):
        if ".." in segment.replace("\\", "/").split("/"):
            raise ContainerValidationError(
                f"Parent traversal '..' not allowed in container mount: {mount!r}"
            )
    if len(parts) == 3 and parts[2] not in ("ro", "rw"):
        raise ContainerValidationError(
            f"Invalid mount mode {parts[2]!r} (expected 'ro' or 'rw') in {mount!r}"
        )
    return mount


def validate_and_quote_container(
    image: str,
    mounts: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    *,
    runtime: Literal["apptainer", "pyxis"] = "apptainer",
    workdir: str | None = None,
) -> QuotedContainerSpec:
    """Strictly validate and `shlex.quote()` Apptainer/Pyxis container fields (`srunx` Bug 2 fix)."""
    clean_image = _reject_shell_injection(image, field_name="image")
    if any(ch.isspace() for ch in clean_image):
        raise ContainerValidationError(f"Whitespace is not permitted in container image: {image!r}")

    clean_mounts = [_validate_mount(m) for m in (mounts or ())]

    clean_env: dict[str, str] = {}
    quoted_env: dict[str, str] = {}
    for key, val in (env or {}).items():
        if not isinstance(key, str) or not _ENV_KEY_RE.fullmatch(key):
            raise ContainerValidationError(f"Invalid container env variable name: {key!r}")
        val_str = str(val)
        if "\x00" in val_str or "\n" in val_str or "\r" in val_str:
            raise ContainerValidationError(
                f"Control characters not permitted in container env {key!r}"
            )
        clean_env[key] = val_str
        quoted_env[key] = shlex.quote(f"{key}={val_str}")

    clean_workdir: str | None = None
    quoted_workdir: str | None = None
    if workdir is not None:
        clean_workdir = _reject_shell_injection(workdir, field_name="workdir")
        if ".." in clean_workdir.replace("\\", "/").split("/"):
            raise ContainerValidationError(
                f"Parent traversal '..' not allowed in container workdir: {workdir!r}"
            )
        quoted_workdir = shlex.quote(clean_workdir)

    quoted_image = shlex.quote(clean_image)
    quoted_mounts = [shlex.quote(m) for m in clean_mounts]

    argv: list[str] = []
    if runtime == "apptainer":
        argv.extend(["apptainer", "exec"])
        for mount in clean_mounts:
            argv.extend(["--bind", mount])
        for key, val_str in clean_env.items():
            argv.extend(["--env", f"{key}={val_str}"])
        if clean_workdir is not None:
            argv.extend(["--pwd", clean_workdir])
        argv.append(clean_image)
    elif runtime == "pyxis":
        argv.append(f"--container-image={clean_image}")
        if clean_mounts:
            argv.append(f"--container-mounts={','.join(clean_mounts)}")
        for key, val_str in clean_env.items():
            argv.append(f"--container-env={key}={val_str}")
        if clean_workdir is not None:
            argv.append(f"--container-workdir={clean_workdir}")
    else:
        raise ContainerValidationError(f"Unsupported container runtime: {runtime!r}")

    shell_command = " ".join(shlex.quote(tok) for tok in argv)

    return QuotedContainerSpec(
        runtime=runtime,
        image=clean_image,
        quoted_image=quoted_image,
        mounts=clean_mounts,
        quoted_mounts=quoted_mounts,
        env=clean_env,
        quoted_env=quoted_env,
        workdir=clean_workdir,
        quoted_workdir=quoted_workdir,
        argv=argv,
        shell_command=shell_command,
    )


def validate_remote_path(path: str, *, field_name: str = "work_dir") -> str:
    """Validate a remote POSIX path, rejecting shell metacharacters while allowing safe env vars.

    Allowlisted variables (`$HOME`, `${HOME}`, `$USER`, `${USER}`, `$SCRATCH`, `${SCRATCH}`)
    are permitted for remote expansion; shell metacharacters (`;`, `|`, `&`, backticks, `$(`,
    `>`, `<`, newlines, quotes, backslashes) and leading option dashes are strictly rejected.
    """
    if not isinstance(path, str) or not path.strip():
        raise ValueError(f"Remote {field_name} must be a non-empty string")
    for bad in _REMOTE_PATH_FORBIDDEN_FRAGMENTS:
        if bad in path:
            raise ValueError(
                f"Forbidden shell metacharacter {bad!r} in remote {field_name}: {path!r}"
            )
    clean = path.strip()
    if clean.startswith("-"):
        raise ValueError(
            f"Remote {field_name} must not start with '-' (option injection): {path!r}"
        )
    return clean


def _normalize_remote_tilde(clean: str) -> str:
    if clean == "~":
        return "$HOME"
    if clean.startswith("~/"):
        return f"$HOME/{clean[2:]}"
    return clean


def quote_remote_shell_path(path: str, *, field_name: str = "work_dir") -> str:
    """Return a double-quoted remote shell expression expanding ONLY allowlisted env vars.

    Expands `$HOME`, `${HOME}`, `$USER`, `${USER}`, `$SCRATCH`, and `${SCRATCH}` cleanly on
    the remote host without single-quote suppression, while escaping every other `$` sign as
    `\\$` so arbitrary variables cannot expand.
    """
    clean = _normalize_remote_tilde(validate_remote_path(path, field_name=field_name))
    out: list[str] = []
    i = 0
    n = len(clean)
    while i < n:
        ch = clean[i]
        if ch == "$":
            braced = _SAFE_BRACED_REMOTE_VAR_RE.match(clean[i:])
            if braced:
                out.append(braced.group(0))
                i += len(braced.group(0))
                continue
            plain = _SAFE_PLAIN_REMOTE_VAR_RE.match(clean[i:])
            if plain:
                out.append(plain.group(0))
                i += len(plain.group(0))
                continue
            out.append(r"\$")
            i += 1
            continue
        out.append(ch)
        i += 1
    return f'"{"".join(out)}"'


def format_remote_rsync_path(path: str, *, field_name: str = "remote_dir") -> str:
    """Format a validated remote path for `rsync` (`host:<path>`), allowing only safe env vars."""
    clean = _normalize_remote_tilde(validate_remote_path(path, field_name=field_name))
    out: list[str] = []
    i = 0
    n = len(clean)
    while i < n:
        ch = clean[i]
        if ch == "$":
            braced = _SAFE_BRACED_REMOTE_VAR_RE.match(clean[i:])
            if braced:
                out.append(braced.group(0))
                i += len(braced.group(0))
                continue
            plain = _SAFE_PLAIN_REMOTE_VAR_RE.match(clean[i:])
            if plain:
                out.append(plain.group(0))
                i += len(plain.group(0))
                continue
            out.append(r"\$")
            i += 1
            continue
        if ch == " ":
            out.append(r"\ ")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


class LintFinding(BaseModel):
    """One diagnostic finding produced by the physics `sbatch` pre-flight linter."""

    rule: str
    severity: Literal["error", "warning", "info"]
    line: int | None = None
    message: str
    hint: str = ""


class SbatchLintReport(BaseModel):
    """Structured pre-flight lint report for a Slurm `sbatch` submission script."""

    passed: bool
    errors: list[LintFinding] = Field(default_factory=list)
    warnings: list[LintFinding] = Field(default_factory=list)
    info: list[LintFinding] = Field(default_factory=list)
    parsed_directives: dict[str, str] = Field(default_factory=dict)


def _parse_sbatch_directive(directive_body: str) -> tuple[str, str] | None:
    """Parse `--key=value`, `--key value`, or `-t value` from an `#SBATCH` line."""
    try:
        tokens = shlex.split(directive_body, comments=True)
    except ValueError:
        tokens = directive_body.split()
    if not tokens:
        return None
    head = tokens[0]
    if head.startswith("--") and "=" in head:
        k, v = head.split("=", 1)
        return k, v
    if head.startswith("-") and len(tokens) >= 2:
        return head, tokens[1]
    if head.startswith("-"):
        return head, "true"
    return None


def _find_unquoted_vars_in_line(line: str) -> list[str]:
    """Detect unquoted `$VAR` / `${VAR}` expansions in a shell command line."""
    found: list[str] = []
    in_single = False
    in_double = False
    escaped = False
    i = 0
    n = len(line)

    while i < n:
        ch = line[i]
        if escaped:
            escaped = False
            i += 1
            continue
        if ch == "\\" and not in_single:
            escaped = True
            i += 1
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            i += 1
            continue
        if ch == "#" and not in_single and not in_double and (i == 0 or line[i - 1].isspace()):
            break
        if ch == "$" and not in_single and not in_double:
            # Skip arithmetic $((...)) and command substitution $(...)
            if i + 1 < n and line[i + 1] == "(":
                i += 2
                continue
            # Allow RHS of pure scalar variable assignments like `FOO=$BAR`
            prefix = line[:i]
            if re.match(r"^\s*(?:export\s+)?[A-Za-z_][A-Za-z0-9_]*=$", prefix):
                i += 1
                continue
            m = re.match(r"^\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*|[0-9]+))", line[i:])
            if m:
                found.append(m.group(0))
                i += len(m.group(0))
                continue
        i += 1
    return found


def _check_dangerous_rm(line: str) -> str | None:
    """Return a reason string if `line` contains a dangerous `rm -rf` command."""
    # Split simple compound commands on &&, ||, ;
    segments = re.split(r"(?:&&|\|\||;)", line)
    for seg in segments:
        stripped = seg.strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            tokens = shlex.split(stripped, comments=True)
        except ValueError:
            tokens = stripped.split()
        if not tokens:
            continue
        cmd = tokens[0]
        if cmd not in ("rm", "/bin/rm", "/usr/bin/rm"):
            continue

        has_recursive = False
        has_force = False
        targets: list[str] = []
        after_double_dash = False
        for tok in tokens[1:]:
            if tok == "--" and not after_double_dash:
                after_double_dash = True
                continue
            if not after_double_dash and tok.startswith("--"):
                if tok == "--recursive":
                    has_recursive = True
                elif tok == "--force":
                    has_force = True
            elif not after_double_dash and tok.startswith("-") and len(tok) > 1:
                flags = tok[1:]
                if "r" in flags or "R" in flags:
                    has_recursive = True
                if "f" in flags:
                    has_force = True
            else:
                targets.append(tok)

        if not (has_recursive and has_force):
            continue

        for target in targets:
            norm = target.strip("\"'")
            if norm in _DANGEROUS_RM_TARGETS or norm.startswith(("$HOME/", "${HOME}/", "~/")):
                return f"Dangerous recursive force delete `rm -rf {target}`"
            if any(norm.endswith(ext) or ext in norm for ext in _PROTECTED_BINARY_PATTERNS):
                return f"Dangerous `rm -rf` targeting scientific binary pattern `{target}`"
            if norm.startswith("$") and "/" not in norm:
                return (
                    f"Dangerous `rm -rf {target}` with bare variable expansion "
                    "(if unset or '/', destroys workspace)"
                )
            if norm.endswith("/*") or norm == "*":
                return f"Dangerous wildcard recursive delete `rm -rf {target}`"

    return None


def validate_sbatch_script(script_text: str) -> SbatchLintReport:
    """Lint a Slurm `sbatch` script for physics HPC correctness and safety before submission."""
    lines = script_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    errors: list[LintFinding] = []
    warnings: list[LintFinding] = []
    info: list[LintFinding] = []
    parsed_directives: dict[str, str] = {}

    if not lines or not lines[0].startswith("#!"):
        errors.append(
            LintFinding(
                rule="missing_shebang",
                severity="error",
                line=1,
                message="sbatch script must start with a shebang (e.g. `#!/bin/bash`).",
                hint="Add `#!/bin/bash` as line 1.",
            )
        )

    seen_executable = False
    has_strict_mode = False
    has_home_cache_redirect = False
    has_blas_thread_cap = False
    uses_scientific_tool = False
    in_heredoc_delim: str | None = None

    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()

        if in_heredoc_delim is not None:
            if stripped == in_heredoc_delim:
                in_heredoc_delim = None
            continue

        if idx == 1 and stripped.startswith("#!"):
            continue
        if not stripped:
            continue

        sbatch_match = _SBATCH_LINE_RE.match(stripped)
        if sbatch_match:
            if seen_executable:
                errors.append(
                    LintFinding(
                        rule="late_sbatch_directive",
                        severity="error",
                        line=idx,
                        message="`#SBATCH` directive placed after an executable command is silently ignored by Slurm.",
                        hint="Move all `#SBATCH` lines above the first shell command.",
                    )
                )
            parsed = _parse_sbatch_directive(sbatch_match.group(1))
            if parsed is not None:
                key, val = parsed
                parsed_directives[key] = val
            continue

        if stripped.startswith("#"):
            continue

        seen_executable = True

        # Detect start of heredoc so body text is not mis-linted as shell commands.
        hd_match = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?", stripped)
        if hd_match:
            in_heredoc_delim = hd_match.group(1)

        if re.search(r"\bset\s+-[A-Za-z]*e", stripped):
            has_strict_mode = True
        if any(var in stripped for var in _HOME_CACHE_ENV_VARS):
            has_home_cache_redirect = True
        if "OMP_NUM_THREADS" in stripped or "OPENBLAS_NUM_THREADS" in stripped:
            has_blas_thread_cap = True
        if _PYTHON_OR_SCIENTIFIC_TOOLS_RE.search(stripped):
            uses_scientific_tool = True

        rm_reason = _check_dangerous_rm(stripped)
        if rm_reason is not None:
            errors.append(
                LintFinding(
                    rule="dangerous_rm_rf",
                    severity="error",
                    line=idx,
                    message=rm_reason,
                    hint="Use explicit safe cleanup or `lemmata-gc` quarantine; guard variables with `${VAR:?}`.",
                )
            )

        unquoted = _find_unquoted_vars_in_line(raw_line)
        if unquoted:
            warnings.append(
                LintFinding(
                    rule="unquoted_variable",
                    severity="warning",
                    line=idx,
                    message=f"Unquoted shell variable expansion(s): {', '.join(unquoted)}",
                    hint="Wrap variable expansions in double quotes (e.g. `\"$SCRATCH\"`) to prevent word-splitting.",
                )
            )

    # Required #SBATCH resource directives
    time_val = parsed_directives.get("--time") or parsed_directives.get("-t")
    if not time_val:
        errors.append(
            LintFinding(
                rule="missing_time",
                severity="error",
                message="Missing `#SBATCH --time` (or `-t`) walltime directive.",
                hint="Add e.g. `#SBATCH --time=04:00:00`.",
            )
        )
    elif not _SLURM_TIME_RE.fullmatch(time_val):
        errors.append(
            LintFinding(
                rule="invalid_time_format",
                severity="error",
                message=f"Invalid `#SBATCH --time` value: {time_val!r}.",
                hint="Use Slurm format `HH:MM:SS` or `D-HH:MM:SS`.",
            )
        )

    mem_val = (
        parsed_directives.get("--mem")
        or parsed_directives.get("--mem-per-cpu")
        or parsed_directives.get("--mem-per-gpu")
    )
    if not mem_val:
        errors.append(
            LintFinding(
                rule="missing_mem",
                severity="error",
                message="Missing `#SBATCH --mem` (or `--mem-per-cpu`) memory directive.",
                hint="Add e.g. `#SBATCH --mem=16G`.",
            )
        )
    elif not _SLURM_MEM_RE.fullmatch(mem_val):
        errors.append(
            LintFinding(
                rule="invalid_mem_format",
                severity="error",
                message=f"Invalid `#SBATCH --mem` value: {mem_val!r}.",
                hint="Use numeric size with unit suffix such as `4G`, `32000M`, or `16G`.",
            )
        )

    job_name = parsed_directives.get("--job-name") or parsed_directives.get("-J")
    if not job_name:
        errors.append(
            LintFinding(
                rule="missing_job_name",
                severity="error",
                message="Missing `#SBATCH --job-name` (or `-J`) directive.",
                hint="Add e.g. `#SBATCH --job-name=physics_sweep`.",
            )
        )

    if uses_scientific_tool and not has_home_cache_redirect:
        warnings.append(
            LintFinding(
                rule="home_cache_redirect",
                severity="warning",
                message="No `$HOME` cache redirects detected (risk of exceeding HPC `$HOME` quota).",
                hint=(
                    "Redirect caches to scratch/tmp: "
                    "`export XDG_CACHE_HOME=\"$SCRATCH/.cache\" MPLCONFIGDIR=\"$TMPDIR/mpl\" "
                    "UV_CACHE_DIR=\"$SCRATCH/.cache/uv\" PIP_CACHE_DIR=\"$SCRATCH/.cache/pip\"`"
                ),
            )
        )

    cpus_val = parsed_directives.get("--cpus-per-task") or parsed_directives.get("-c")
    if cpus_val and cpus_val.isdigit() and int(cpus_val) > 1 and not has_blas_thread_cap:
        info.append(
            LintFinding(
                rule="blas_threads_unset",
                severity="info",
                message=(
                    f"`--cpus-per-task={cpus_val}` requested without `OMP_NUM_THREADS` / `OPENBLAS_NUM_THREADS`."
                ),
                hint="Export `OMP_NUM_THREADS=\"$SLURM_CPUS_PER_TASK\"` to avoid thread oversubscription.",
            )
        )

    if not has_strict_mode:
        info.append(
            LintFinding(
                rule="missing_strict_mode",
                severity="info",
                message="Script does not enable `set -euo pipefail`.",
                hint="Add `set -euo pipefail` near the top so intermediate errors abort cleanly.",
            )
        )

    if "--output" not in parsed_directives and "-o" not in parsed_directives:
        info.append(
            LintFinding(
                rule="missing_output_log",
                severity="info",
                message="No `#SBATCH --output` path specified (defaults to `slurm-%j.out`).",
                hint="Add `#SBATCH --output=logs/%x-%j.out` for organized job logs.",
            )
        )

    return SbatchLintReport(
        passed=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        info=info,
        parsed_directives=parsed_directives,
    )
