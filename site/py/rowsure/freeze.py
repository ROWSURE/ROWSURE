"""Calibration arm selection (E1), blind gold sealing (D2), and freeze.json builder."""
import hashlib
import json
import platform
import subprocess
from pathlib import Path

import yaml

from rowsure.contracts import Gold
from rowsure.metrics import metrics


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


CANDIDATES = ("S", "U", "I", "F")  # Simplest first.
WRONG_PENALTY = 5
CHECK_PENALTY = 10
TIE_MARGIN = 2.0  # Points per 100 requests.


def pick_arm(scores, *, field="selection_score", candidates=CANDIDATES):
    """Return the simplest arm within the tie margin of the best score."""
    best = max(scores[arm][field] for arm in candidates)
    return next(arm for arm in candidates if best - scores[arm][field] <= TIE_MARGIN + 1e-9)


def select_shipped_arm(arm_rows_by_arm, *, candidates=CANDIDATES):
    """Apply the E1 rule and return (shipped_arm, scores_by_arm).

    Each arm scores correct accepts minus five times wrong accepts, per 100 requests.
    REVIEW and ABSTAIN score 0. Candidates are ordered from simplest to most complex.
    """
    scores, ids = {}, None
    for arm in candidates:
        rows = arm_rows_by_arm.get(arm)
        if not rows:
            raise ValueError(f"missing calibration rows for arm {arm}")
        arm_ids = {r["id"] for r in rows}
        if ids is not None and arm_ids != ids:
            raise ValueError("candidate arms must be scored on the same requests")
        ids = arm_ids
        m = metrics(rows)
        correct = m["accepted"] - m["wrong"]
        scores[arm] = dict(
            m,
            correct=correct,
            selection_score=100 * (correct - WRONG_PENALTY * m["wrong"]) / m["n"],
            selection_score_10=100 * (correct - CHECK_PENALTY * m["wrong"]) / m["n"],
        )
    return pick_arm(scores, candidates=candidates), scores


def seal_gold(gold_records):
    """Validate Gold records and return canonical order-independent SHA-256 (D2)."""
    validated = [
        g.model_dump() if isinstance(g, Gold) else Gold.model_validate(g).model_dump()
        for g in gold_records
    ]
    ids = [g["request_id"] for g in validated]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate request_id in gold records")
    canonical = sorted(validated, key=lambda g: g["request_id"])
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {"count": len(canonical), "sha256": hashlib.sha256(payload).hexdigest()}


REQUIRED_FREEZE_KEYS = (
    "git_commit",
    "model",
    "revision",
    "prompts",
    "shipped_arm",
    "ocr",
    "environment",
    "manifests",
    "gold_sha256",
    "seed",
)


def validate_freeze(record: dict) -> dict:
    """Ensure freeze.json contains all required non-empty fields and valid shipped_arm."""
    missing = [k for k in REQUIRED_FREEZE_KEYS if k not in record or record[k] in (None, "", {})]
    if missing:
        raise ValueError(f"incomplete freeze record: {missing}")
    if record["shipped_arm"] not in ("S", "U", "I", "F"):
        raise ValueError(f"invalid shipped_arm: {record['shipped_arm']}")
    digest = record["gold_sha256"]
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError("invalid gold_sha256")
    return record


def build_freeze_record(
    *,
    shipped_arm: str,
    gold_sha256: str,
    calibration_scores=None,
    manifests=None,
    reported_runtime=None,
    protocol=None,
    root: Path | None = None,
):
    """Build and validate the freeze-v1 manifest record."""
    repo = Path(root) if root is not None else Path(__file__).resolve().parents[2]
    exp = yaml.safe_load((repo / "configs" / "experiments.yaml").read_text(encoding="utf-8"))
    scope = yaml.safe_load((repo / "configs" / "scope.yaml").read_text(encoding="utf-8"))

    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"]).decode().strip()
    prompts = {
        p.name: _sha256_file(p) for p in sorted((repo / "prompts").glob("*.txt"))
    }
    env = {
        "python": platform.python_version(),
        "requirements_cpu_sha256": _sha256_file(repo / "requirements-cpu.lock"),
        "requirements_gpu_sha256": _sha256_file(repo / "requirements-gpu.lock"),
    }
    manifest_hashes = dict(manifests or {"experiments_yaml": _sha256_file(repo / "configs" / "experiments.yaml")})
    if reported_runtime is not None:
        env['reported_gpu_runtime'] = reported_runtime
    record = {
        "tag": "freeze-v1",
        "git_commit": commit,
        "model": exp["model"],
        "revision": exp["revision"],
        "precision": exp.get("precision", "fp16"),
        "seed": exp["seed"],
        "shipped_arm": shipped_arm,
        "prompts": prompts,
        "ocr": scope["ocr"],
        "environment": env,
        "manifests": manifest_hashes,
        "gold_sha256": gold_sha256,
        "calibration": calibration_scores or {},
        "policy_sha256": _sha256_file(repo / "configs/policy.yaml"),
        "protocol": protocol or {},
    }
    return validate_freeze(record)
