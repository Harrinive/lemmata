"""Per-cluster SSH/MFA authentication circuit breaker preventing account lockouts (`OpenResearch#713`).

Persists cluster failure state in `.lemmata/hpc_circuit.json` and trips immediately on any SSH
authentication or Duo/MFA error with a 15-minute cooldown (900 s), ensuring background polling loops
never trigger university fail2ban bans or account lockouts.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from lemmata_core.config import LOCAL_STATE_DIR
from pydantic import BaseModel, Field

DEFAULT_COOLDOWN_SECONDS = 15 * 60  # 15 minutes

_AUTH_MFA_MARKERS: tuple[str, ...] = (
    "permission denied",
    "authentication failed",
    "too many authentication failures",
    "account locked",
    "account is locked",
    "fail2ban",
    "keyboard-interactive",
    "duo",
    "two-factor",
    "2fa",
    "mfa",
    "passcode",
    "verification code",
    "pam_authenticate",
    "host key verification failed",
    "publickey",
    "no more authentication methods",
)


def is_auth_or_mfa_error(text: str) -> bool:
    """Return True if an SSH/cluster error string indicates an authentication or MFA failure."""
    lowered = text.lower()
    return any(marker in lowered for marker in _AUTH_MFA_MARKERS)


class CircuitBreakerOpenError(RuntimeError):
    """Raised when a cluster circuit breaker is open (cooldown active)."""

    def __init__(self, cluster: str, remaining_seconds: float, last_error: str = "") -> None:
        self.cluster = cluster
        self.remaining_seconds = remaining_seconds
        self.last_error = last_error
        detail = f" (last error: {last_error})" if last_error else ""
        super().__init__(
            f"Auth circuit breaker OPEN for cluster '{cluster}'; "
            f"retry blocked for {remaining_seconds:.0f}s to prevent account lockout{detail}."
        )


class ClusterCircuitState(BaseModel):
    """Persistent per-cluster circuit breaker state."""

    cluster: str
    tripped: bool = False
    trip_count: int = 0
    last_error: str = ""
    tripped_at: float | None = None
    cooldown_until: float | None = None


class CircuitCheckResult(BaseModel):
    """Result of checking whether a cluster is currently allowed to accept SSH traffic."""

    cluster: str
    allowed: bool
    remaining_seconds: float = 0.0
    state: ClusterCircuitState


class _CircuitStoreModel(BaseModel):
    schema_version: int = 1
    clusters: dict[str, ClusterCircuitState] = Field(default_factory=dict)


class AuthCircuitBreaker:
    """Persistent per-cluster auth/MFA circuit breaker backed by `.lemmata/hpc_circuit.json`."""

    def __init__(
        self,
        project_root: Path | str | None = None,
        *,
        state_path: Path | str | None = None,
        default_cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS,
        now_fn: Callable[[], float] | None = None,
    ) -> None:
        if state_path is not None:
            self.state_path = Path(state_path)
        else:
            root = Path(project_root or ".")
            self.state_path = root / LOCAL_STATE_DIR / "hpc_circuit.json"
        self.default_cooldown_seconds = max(1, int(default_cooldown_seconds))
        self._now = now_fn or time.time

    @staticmethod
    def _norm_cluster(cluster: str) -> str:
        return cluster.strip().lower()

    def _load(self) -> _CircuitStoreModel:
        if not self.state_path.is_file():
            return _CircuitStoreModel()
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            return _CircuitStoreModel.model_validate(raw)
        except (OSError, ValueError):
            return _CircuitStoreModel()

    def _save(self, store: _CircuitStoreModel) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(store.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            prefix=".hpc_circuit.", suffix=".tmp", dir=str(self.state_path.parent)
        )
        try:
            os.chmod(tmp_name, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.state_path)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise

    def check(self, cluster: str) -> CircuitCheckResult:
        """Check whether SSH traffic to `cluster` is allowed, expiring elapsed cooldowns."""
        key = self._norm_cluster(cluster)
        store = self._load()
        state = store.clusters.get(key)
        if state is None:
            fresh = ClusterCircuitState(cluster=key)
            return CircuitCheckResult(cluster=key, allowed=True, remaining_seconds=0.0, state=fresh)

        now = float(self._now())
        if state.tripped and state.cooldown_until is not None:
            remaining = state.cooldown_until - now
            if remaining > 0:
                return CircuitCheckResult(
                    cluster=key,
                    allowed=False,
                    remaining_seconds=remaining,
                    state=state,
                )
            # Cooldown expired: close circuit cleanly and persist.
            closed = state.model_copy(update={"tripped": False, "cooldown_until": None})
            store.clusters[key] = closed
            self._save(store)
            return CircuitCheckResult(
                cluster=key,
                allowed=True,
                remaining_seconds=0.0,
                state=closed,
            )

        return CircuitCheckResult(cluster=key, allowed=True, remaining_seconds=0.0, state=state)

    def assert_allowed(self, cluster: str) -> None:
        """Raise `CircuitBreakerOpenError` immediately if `cluster` is in auth cooldown."""
        result = self.check(cluster)
        if not result.allowed:
            raise CircuitBreakerOpenError(
                cluster=result.cluster,
                remaining_seconds=result.remaining_seconds,
                last_error=result.state.last_error,
            )

    def record_auth_failure(
        self,
        cluster: str,
        error: str,
        *,
        cooldown_seconds: int | None = None,
    ) -> ClusterCircuitState:
        """Trip the breaker immediately on an auth/MFA error with 15-minute default cooldown."""
        key = self._norm_cluster(cluster)
        now = float(self._now())
        cooldown = (
            max(1, int(cooldown_seconds))
            if cooldown_seconds is not None
            else self.default_cooldown_seconds
        )
        store = self._load()
        prev = store.clusters.get(key) or ClusterCircuitState(cluster=key)
        updated = ClusterCircuitState(
            cluster=key,
            tripped=True,
            trip_count=prev.trip_count + 1,
            last_error=error.strip()[:500],
            tripped_at=now,
            cooldown_until=now + cooldown,
        )
        store.clusters[key] = updated
        self._save(store)
        return updated

    def record_success(self, cluster: str) -> ClusterCircuitState:
        """Record a successful cluster interaction, clearing tripped state."""
        key = self._norm_cluster(cluster)
        store = self._load()
        prev = store.clusters.get(key) or ClusterCircuitState(cluster=key)
        updated = prev.model_copy(update={"tripped": False, "cooldown_until": None})
        store.clusters[key] = updated
        self._save(store)
        return updated

    def reset(self, cluster: str) -> ClusterCircuitState:
        """Manually reset a cluster's circuit breaker after re-authenticating."""
        key = self._norm_cluster(cluster)
        store = self._load()
        prev = store.clusters.get(key) or ClusterCircuitState(cluster=key)
        cleared = ClusterCircuitState(
            cluster=key,
            tripped=False,
            trip_count=prev.trip_count,
            last_error="",
            tripped_at=None,
            cooldown_until=None,
        )
        store.clusters[key] = cleared
        self._save(store)
        return cleared

    def status_all(self) -> dict[str, CircuitCheckResult]:
        """Return evaluated circuit check status for every tracked cluster."""
        store = self._load()
        return {name: self.check(name) for name in sorted(store.clusters)}
