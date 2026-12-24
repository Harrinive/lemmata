#!/usr/bin/env python3
"""Sequential `beforeEdit` hook dispatcher for `hotic/acpira` `.agents/hooks.json`.

Forwards the identical stdin JSON payload sequentially to:
1. `guard_gitignored_binaries.py`
2. `check_nan_and_conventions.py`

Fails closed immediately on the first non-zero exit code (exit code 2 on policy block
or missing hook script).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BEFORE_EDIT_HOOKS: tuple[str, ...] = (
    "guard_gitignored_binaries.py",
    "check_nan_and_conventions.py",
)


def main(argv: list[str] | None = None) -> int:
    forwarded_args = list(sys.argv[1:] if argv is None else argv)
    stdin_payload = "" if sys.stdin.isatty() else sys.stdin.read()
    hooks_dir = Path(__file__).resolve().parent

    for script_name in BEFORE_EDIT_HOOKS:
        script_path = hooks_dir / script_name
        if not script_path.is_file():
            print(
                f"[lemmata-before-edit] BLOCKED (fail-closed): missing hook script {script_path}",
                file=sys.stderr,
            )
            return 2

        try:
            proc = subprocess.run(
                [sys.executable, str(script_path), *forwarded_args],
                input=stdin_payload,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as exc:
            print(
                f"[lemmata-before-edit] BLOCKED (fail-closed): failed to run {script_name}: {exc}",
                file=sys.stderr,
            )
            return 2

        if proc.stdout:
            sys.stdout.write(proc.stdout)
            sys.stdout.flush()
        if proc.stderr:
            sys.stderr.write(proc.stderr)
            sys.stderr.flush()

        if proc.returncode != 0:
            return proc.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
