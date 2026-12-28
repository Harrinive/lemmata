"""Physics conventions lock (`lemmata/conventions.yaml`) and `ASSERT_CONVENTION` checking."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

ASSERT_CONVENTION_RE = re.compile(
    r"ASSERT_CONVENTION\s*\(\s*([A-Za-z0-9_.-]+)\s*==\s*([^)\n]+?)\s*\)"
)


class ConventionLock(BaseModel):
    """Canonical unit, sign, and numerical convention lock (`lemmata/conventions.yaml`)."""

    schema_version: int = 1
    hbar: str = "1"
    frequency_unit: str | None = None
    energy_unit: str | None = None
    time_unit: str | None = None
    fourier_sign: str = "exp(-i*omega*t)"
    hamiltonian_factor: str | None = None
    chi_convention: str | None = None
    lamb_booked_separately: bool | None = None
    bare_to_dressed_rule: str | None = None
    metric_signature: str | None = None
    custom: dict[str, Any] = Field(default_factory=dict)
    labels: dict[str, str] = Field(default_factory=dict)

    def flat_map(self) -> dict[str, str]:
        """Return a flat string dictionary of all conventions for assertion matching."""
        base = self.model_dump(exclude={"schema_version", "custom", "labels"})
        out: dict[str, str] = {}
        for k, v in base.items():
            if v is not None:
                out[k] = str(v)
        for k, v in self.custom.items():
            out[k] = str(v)
        return out

    def canonical_sha256(self) -> str:
        """Deterministic content hash for staleness and verification receipts (excludes display labels)."""
        payload = json.dumps(
            self.model_dump(mode="json", exclude={"labels"}),
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def superconducting_qubit_conventions() -> ConventionLock:
    """Return the opt-in superconducting-qubit convention preset."""
    return ConventionLock(
        hbar="1",
        frequency_unit="GHz",
        energy_unit="GHz",
        time_unit="ns",
        fourier_sign="exp(-i*omega*t)",
        hamiltonian_factor="2*pi*f",
        chi_convention="scqubits_relative_to_ground_zero",
        lamb_booked_separately=True,
        bare_to_dressed_rule="max_overlap_branch_tracking",
        custom={
            "dispersive_shift_reference": (
                "Compute dressed target_freq directly; do not sum single-qubit chis for |11>."
            ),
            "truncation_convergence_policy": (
                "Verify convergence across at least two Hilbert-space cutoff levels."
            ),
        },
    )


class ConventionAssertion(BaseModel):
    """One `ASSERT_CONVENTION(key == expected)` statement extracted from source or prose."""

    key: str
    expected: str
    file: str | None = None
    line: int | None = None


class ConventionDrift(BaseModel):
    """Mismatch between a source assertion and `lemmata/conventions.yaml`."""

    key: str
    expected_in_source: str
    locked_value: str | None
    file: str | None = None
    line: int | None = None
    reason: str


_ASSERT_START_RE = re.compile(r"ASSERT_CONVENTION\s*\(")
_ASSERT_KEY_EQ_RE = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*==\s*(.+?)\s*$")


def _strip_quotes(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in {"'", '"'}:
        return s[1:-1]
    return s


def parse_convention_assertions(text: str, file: str | None = None) -> list[ConventionAssertion]:
    """Extract all `ASSERT_CONVENTION(key == value)` lines (balanced parens for e.g. `exp(-i*omega*t)`)."""
    results: list[ConventionAssertion] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        pos = 0
        while True:
            m = _ASSERT_START_RE.search(line, pos)
            if m is None:
                break
            depth = 1
            idx = m.end()
            while idx < len(line) and depth > 0:
                ch = line[idx]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                idx += 1
            if depth != 0:
                break
            inner = line[m.end() : idx - 1]
            kv = _ASSERT_KEY_EQ_RE.match(inner)
            if kv:
                results.append(
                    ConventionAssertion(
                        key=kv.group(1).strip(),
                        expected=_strip_quotes(kv.group(2)),
                        file=file,
                        line=lineno,
                    )
                )
            pos = idx
    return results


def _boolean_convention_keys(lock: ConventionLock) -> set[str]:
    raw: dict[str, Any] = {
        k: v
        for k, v in lock.model_dump(exclude={"schema_version", "custom", "labels"}).items()
        if v is not None
    }
    raw.update(lock.custom)
    return {k for k, v in raw.items() if isinstance(v, bool)}


def check_convention_drift(
    lock: ConventionLock, assertions: list[ConventionAssertion]
) -> list[ConventionDrift]:
    """Compare extracted assertions against the locked `conventions.yaml`."""
    locked = lock.flat_map()
    bool_keys = _boolean_convention_keys(lock)
    drifts: list[ConventionDrift] = []
    for assertion in assertions:
        if assertion.key not in locked:
            drifts.append(
                ConventionDrift(
                    key=assertion.key,
                    expected_in_source=assertion.expected,
                    locked_value=None,
                    file=assertion.file,
                    line=assertion.line,
                    reason=f"Key '{assertion.key}' is not declared in lemmata/conventions.yaml",
                )
            )
        else:
            locked_val = locked[assertion.key]
            matches = (
                locked_val.lower() == assertion.expected.lower()
                if assertion.key in bool_keys
                else locked_val == assertion.expected
            )
            if not matches:
                drifts.append(
                    ConventionDrift(
                        key=assertion.key,
                        expected_in_source=assertion.expected,
                        locked_value=locked_val,
                        file=assertion.file,
                        line=assertion.line,
                        reason=(
                            f"Convention drift for '{assertion.key}': "
                            f"source asserts '{assertion.expected}', locked is '{locked_val}'"
                        ),
                    )
                )
    return drifts


def load_conventions(path: Path) -> ConventionLock:
    """Load `conventions.yaml`, returning domain-neutral defaults if missing."""
    if not path.exists():
        return ConventionLock()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return ConventionLock.model_validate(data)


def save_conventions(lock: ConventionLock, path: Path) -> None:
    """Write `conventions.yaml` cleanly."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(lock.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
