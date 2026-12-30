from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from lemmata_core import ClaimNode, ClaimStaleness, RunCard, RunStatus, resolve_workspace_file
from lemmata_kg import (
    MarkdownClaimStore,
    effective_claim_status,
    evaluate_graph_staleness,
    match_relevant_claims,
)
from lemmata_kg.observation import load_state
from lemmata_kg.organizer import _is_retired_node
from lemmata_kg.review_findings import review_findings
from lemmata_runs import LemmataRunStore
from lemmata_runs.hdf5 import sampled_range

from lemmata_cli.workbench_service import WorkbenchService

_LIMIT = 4


def _ranges(out: dict[str, Any], root: Path, run: RunCard) -> None:
    refs = list(dict.fromkeys(run.hdf5_datasets))
    bounds = {
        key: value
        for key, value in run.observables.items()
        if isinstance(value, dict) and {"min", "max"} & value.keys()
    }
    warnings: list[str] = []
    results = []
    requests: dict[str, dict[str, Any]] = {}
    for key, scope in list(bounds.items())[:_LIMIT]:
        if scope.keys() - {"axis", "interval", "min", "max"}:
            warnings.append(
                f"{key}: range unchecked. Select a dataset with the statistic already computed."
            )
            continue
        matches = [ref for ref in refs if key in {ref, ref.partition("#")[2], Path(ref).name}]
        if len(matches) != 1 or matches[0] in requests:
            warnings.append(f"{key}: specify one unique file#/dataset for the range.")
            continue
        requests[matches[0]] = scope
    if len(bounds) > _LIMIT:
        warnings.append(f"Only the first {_LIMIT} reported ranges were checked.")
    if not bounds:
        for ref in refs:
            dataset = ref.partition("#")[2]
            if not dataset.startswith(("/axes/", "/verify/")):
                requests[ref] = {}
            if len(requests) >= _LIMIT:
                break
    for ref, scope in requests.items():
        file, _, dataset = ref.partition("#")
        try:
            relative = resolve_workspace_file(root, file)
            if not relative or not (root / relative).is_file():
                raise ValueError("file unavailable")
            result = sampled_range(
                root / relative, dataset, axis=scope.get("axis"), interval=scope.get("interval")
            )
            results.append({"dataset": ref, **result})
            for key in ("min", "max"):
                if key not in scope:
                    continue
                expected = scope[key]
                actual = result[key]
                if type(expected) not in (int, float) or not (
                    expected == actual
                    if isinstance(actual, int)
                    else math.isclose(expected, actual, rel_tol=1e-10, abs_tol=0)
                ):
                    warnings.append(
                        f"{ref}: reported {key} differs from sampled {key} {result[key]}."
                    )
        except (KeyError, OSError, ValueError, OverflowError, TypeError, RuntimeError) as exc:
            if scope:
                warnings.append(f"{ref}: range unchecked ({exc}).")
    if results:
        out["sampled_ranges"] = results
    if warnings:
        out["range_warnings"] = warnings


def _names(run: RunCard) -> set[str]:
    return set(run.observables) | {
        Path(path).name
        for ref in run.hdf5_datasets
        if (path := ref.partition("#")[2]) and not path.startswith(("/axes/", "/verify/"))
    }


def _related_runs(store: LemmataRunStore, saved: RunCard) -> list[dict[str, Any]]:
    names = _names(saved)
    studies = {tag for tag in saved.tags if tag.startswith("study:")}
    candidates = []
    for run in store.list_runs(status=RunStatus.SUCCESS, limit=100):
        if run.run_id == saved.run_id:
            continue
        shared = names & _names(run)
        direct = bool(
            studies.intersection(run.tags) or set(saved.claim_ids).intersection(run.claim_ids)
        )
        if shared or direct:
            candidates.append((direct, shared, run))
    candidates.sort(key=lambda c: (c[0], len(c[1])), reverse=True)
    rows = []
    for _, shared, run in candidates[:_LIMIT]:
        row: dict[str, Any] = {
            "run_id": run.run_id,
            "name": run.name,
            "health": run.overall_health.value,
            "shared_observables": sorted(shared)[:_LIMIT],
            "observables": {
                k: run.observables[k]
                for k in sorted(shared & run.observables.keys())[:_LIMIT]
                if len(json.dumps(run.observables[k])) <= 256
            },
            "claim_ids": run.claim_ids[:_LIMIT],
        }
        if study := next((tag[6:] for tag in run.tags if tag.startswith("study:")), None):
            row["study"] = study
        rows.append(row)
    return rows


def _claim_row(
    node: ClaimNode,
    *,
    staleness: ClaimStaleness | None = None,
) -> dict[str, Any]:
    eff_status = effective_claim_status(node, staleness)
    row: dict[str, Any] = {
        "id": node.id,
        "title": node.title,
        "status": eff_status.value,
        "summary": (node.summary or node.statement)[:220],
    }
    if staleness is not None and staleness.level != "fresh":
        row["staleness_level"] = staleness.level
        row["staleness_severity"] = staleness.severity
    if ids := sorted({a.run_id for a in node.artifacts if a.run_id}):
        row["run_ids"] = ids[:_LIMIT]
    citations = [
        a.arxiv_id or a.doi or a.zotero_key
        for a in node.artifacts
        if a.arxiv_id or a.doi or a.zotero_key
    ]
    if citations:
        row["citations"] = citations[:_LIMIT]
    return row


def add_evidence_context(
    out: dict[str, Any],
    root: Path,
    *,
    saved: RunCard | None = None,
    store: LemmataRunStore | None = None,
) -> None:
    try:
        effects = out.get("claim_effects", {})
        seeds = set(effects)
        linked_runs: set[str] = set()
        if saved is not None and store is not None:
            if saved.status != RunStatus.SUCCESS:
                return
            _ranges(out, root, saved)
            seeds.update(saved.claim_ids)
            linked_runs.add(saved.run_id)
            if related := _related_runs(store, saved):
                out["related_runs"] = related
                for run in related:
                    linked_runs.add(run["run_id"])
                    seeds.update(run["claim_ids"])
        elif not seeds:
            return

        rows = MarkdownClaimStore(root).list_claims()
        all_nodes = {node.id: node for node, _ in rows}
        all_edges = [edge for _, edges in rows for edge in edges]
        try:
            obs_state = load_state(root)
        except (OSError, ValueError):
            obs_state = None
        staleness_by_id = evaluate_graph_staleness(all_nodes, all_edges, obs_state)
        nodes = {node.id: node for node, _ in rows if not _is_retired_node(node)}
        if saved is not None:
            query = " ".join([saved.name, saved.scientific_intent, *saved.observables])
            direct = sorted(seeds)
        else:
            touched = [node for node, _ in rows if node.id in seeds]
            query = " ".join(node.title for node in touched)
            linked_runs.update(a.run_id for node in touched for a in node.artifacts if a.run_id)
            direct = [
                cid
                for cid, effect in effects.items()
                if effect["status"] == "stale"
                or (
                    cid in staleness_by_id
                    and staleness_by_id[cid].level == "direct"
                )
            ]
            if linked_runs:
                cards = WorkbenchService(root)._load_run_cards()
                evidence = []
                for card in cards:
                    if card.run_id not in linked_runs or card.status != RunStatus.SUCCESS:
                        continue
                    row: dict[str, Any] = {"run_id": card.run_id, "name": card.name}
                    row["claim_ids"] = [
                        n.id for n in touched if any(a.run_id == card.run_id for a in n.artifacts)
                    ]
                    if any(
                        isinstance(v, dict) and {"min", "max"} & v.keys()
                        for v in card.observables.values()
                    ):
                        _ranges(row, root, card)
                    evidence.append(row)
                    if len(evidence) == _LIMIT:
                        break
                if evidence:
                    out["linked_runs"] = evidence
        adjacent: set[str] = set()
        for node, edges in rows:
            if node.id in seeds:
                adjacent.update(edge.target for edge in edges)
            elif any(edge.target in seeds for edge in edges) or any(
                a.run_id in linked_runs for a in node.artifacts
            ):
                adjacent.add(node.id)
        direct.extend(
            sorted(
                adjacent - seeds,
                key=lambda cid: (
                    0 if (cid in staleness_by_id and staleness_by_id[cid].level == "direct") else 1,
                    cid,
                ),
            )
        )
        if query.strip() and len(direct) < _LIMIT:
            matches = match_relevant_claims(
                root,
                query,
                nodes=list(nodes.values()),
                staleness_map=staleness_by_id,
                exclude_ids=seeds.union(direct),
                limit=_LIMIT,
            )
            direct.extend(row["id"] for row in matches)
        selected = [nodes[cid] for cid in dict.fromkeys(direct) if cid in nodes][:_LIMIT]
        if selected:
            findings = review_findings(root, selected)
            result = []
            for node in selected:
                row = _claim_row(node, staleness=staleness_by_id.get(node.id))
                if node.id in findings:
                    row["review"] = findings[node.id]["outcome"]
                result.append(row)
            out["related_claims"] = result
    except Exception as exc:
        out["context_warning"] = f"Saved. Related evidence incomplete ({type(exc).__name__})."
