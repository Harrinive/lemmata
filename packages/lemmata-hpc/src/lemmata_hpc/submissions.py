"""Durable submission identities and reservations for cooperating local adapters."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lemmata_core.admission import write_state
from lemmata_core.models import ClusterJobSpec
from lemmata_core.paths import file_lock

TERMINAL = {'completed', 'failed', 'cancelled', 'timeout', 'out_of_memory', 'rejected'}


class SubmissionStore:
    def __init__(self, root: Path):
        self.root = root
        self.path = root / '.research/cluster_submissions.json'

    def load(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {'intents': {}}

    def reserve(self, spec: ClusterJobSpec, scope: str | None) -> tuple[str, dict[str, Any], bool]:
        payload = spec.model_dump(mode='json', exclude={'submission_id'})
        payload['explicit_fields'] = sorted(spec.model_fields_set - {'submission_id'})
        # Bind local input bytes, so editing a script cannot silently reuse its identity.
        inputs = {}
        for raw in [spec.script_path, *spec.stage_files, *([spec.artifact_manifest_path] if spec.artifact_manifest_path else [])]:
            path = Path(raw).expanduser()
            path = path if path.is_absolute() else self.root / path
            if path.is_file():
                inputs[raw] = hashlib.sha256(path.read_bytes()).hexdigest()
        payload['local_inputs'] = inputs
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        identity = spec.submission_id or 'auto-' + fingerprint[:32]
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', identity):
            raise ValueError('submission_id must contain 1–80 letters, digits, underscores or hyphens')
        with file_lock(self.path):
            data = self.load()
            previous = data['intents'].get(identity)
            if previous is not None:
                if previous['fingerprint'] != fingerprint:
                    raise ValueError(f'Submission {identity} already has a different specification')
                return identity, previous, False
            if scope:
                policy_path = self.root / '.research/cluster_admission.json'
                policy = json.loads(policy_path.read_text()) if policy_path.exists() else {}
                selected = policy.get('scopes', {}).get(scope)
                if selected is None or selected.get('max_cluster_jobs') is None:
                    raise ValueError('Managed cluster submission requires a task job estimate in supervisor policy')
                limit = selected['max_cluster_jobs']
                count = sum(row['state'] not in TERMINAL for row in data['intents'].values())
                if count >= limit:
                    raise ValueError(f'Managed cluster job limit {limit} reached ({count} active or uncertain submissions)')
            record = {'fingerprint': fingerprint, 'spec': spec.model_dump(mode='json'),
                      'scope': scope, 'state': 'submitting', 'created_at': datetime.now(UTC).isoformat()}
            data['intents'][identity] = record
            write_state(self.path, data)
            return identity, record, True

    def update(self, identity: str, **updates):
        with file_lock(self.path):
            data = self.load()
            data['intents'][identity].update(updates)
            write_state(self.path, data)

    def update_job(self, cluster: str, job_id: str, state: str):
        with file_lock(self.path):
            data = self.load()
            for row in data['intents'].values():
                if row.get('job_id') == job_id and row['spec']['cluster'].lower() == cluster.lower():
                    row['state'] = state
            write_state(self.path, data)
