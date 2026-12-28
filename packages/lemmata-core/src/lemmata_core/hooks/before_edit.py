"""Sequential `beforeEdit` hook dispatcher running binary/contract guard then convention/NaN checks.

Pure Python stdlib. Runs both guards in-process against the same stdin payload and fails
closed on the first non-zero exit code.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any


def _load_sibling(name: str) -> Any:
    path = Path(__file__).resolve().parent / f"{name}.py"
    if not path.is_file():
        raise FileNotFoundError(f"Missing hook module {path}")
    mod_name = f"_lemmata_hook_{name}"
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load hook module {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str] | None = None, *, stdin_text: str | None = None) -> int:
    forwarded_args = list(sys.argv[1:] if argv is None else argv)
    payload = ("" if sys.stdin.isatty() else sys.stdin.read()) if stdin_text is None else stdin_text

    for mod_name in ("guard_binaries", "check_conventions"):
        try:
            mod = _load_sibling(mod_name)
        except Exception as exc:
            print(
                f"[lemmata-before-edit] BLOCKED (fail-closed): failed to load {mod_name}: {exc}",
                file=sys.stderr,
            )
            return 2
        rc = int(mod.main(forwarded_args, stdin_text=payload))
        if rc != 0:
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
