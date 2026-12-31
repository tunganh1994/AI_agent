"""Reference Management & Traceability subsystem (Phase G1).

Tracks real, verifiable reference files (SHA-256, source path, version, category)
without modifying or deleting originals. Enforces mandatory style reference checks
before asset generation or editing.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .schemas import compute_sha256_file


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ReferenceRecord:
    ref_id: str
    asset_id: str
    category: str  # "style_guide" | "character_master" | "environment_master" | "registry" | "approved_asset" | "visual_reference"
    source_path: str
    sha256: str
    bytes: int
    version: int = 1
    mandatory: bool = False
    status: str = "VERIFIED"  # "VERIFIED" | "MISSING" | "HASH_MISMATCH"
    metadata: dict[str, Any] = field(default_factory=dict)
    registered_at: str = field(default_factory=_utc_now)


class ReferenceManager:
    """Manages versioned, hash-verified references and asset traceability."""

    def __init__(self, manifest_path: str | Path | None = None) -> None:
        self.manifest_path = Path(manifest_path) if manifest_path else None
        self.references: dict[str, ReferenceRecord] = {}
        self.traceability: dict[str, list[str]] = {}
        if self.manifest_path and self.manifest_path.exists():
            self._load()

    def _load(self) -> None:
        assert self.manifest_path is not None
        raw = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        for item in raw.get("references", []):
            rec = ReferenceRecord(**item)
            self.references[rec.ref_id] = rec
        self.traceability = {k: list(v) for k, v in raw.get("traceability", {}).items()}

    def save(self) -> None:
        if not self.manifest_path:
            return
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "1.0.0",
            "updated_at": _utc_now(),
            "references": [asdict(r) for r in self.references.values()],
            "traceability": self.traceability,
        }
        self.manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def register_reference(
        self,
        ref_id: str,
        asset_id: str,
        category: str,
        source_path: str | Path,
        mandatory: bool = False,
        metadata: dict[str, Any] | None = None,
    ) -> ReferenceRecord:
        p = Path(source_path)
        if not p.is_file():
            raise FileNotFoundError(f"REFERENCE_FILE_NOT_FOUND: {p}")

        digest = compute_sha256_file(p)
        size = p.stat().st_size
        version = 1
        if ref_id in self.references:
            prev = self.references[ref_id]
            version = prev.version + (1 if prev.sha256 != digest else 0)

        rec = ReferenceRecord(
            ref_id=ref_id,
            asset_id=asset_id,
            category=category,
            source_path=str(p),
            sha256=digest,
            bytes=size,
            version=version,
            mandatory=mandatory,
            status="VERIFIED",
            metadata=metadata or {},
        )
        self.references[ref_id] = rec
        self.save()
        return rec

    def verify_reference(self, ref_id: str) -> dict[str, Any]:
        rec = self.references.get(ref_id)
        if rec is None:
            return {"ok": False, "ref_id": ref_id, "error_code": "REF_NOT_REGISTERED"}
        p = Path(rec.source_path)
        if not p.is_file():
            rec.status = "MISSING"
            return {"ok": False, "ref_id": ref_id, "error_code": "REF_MISSING", "source_path": rec.source_path}
        actual_sha = compute_sha256_file(p)
        if actual_sha != rec.sha256:
            rec.status = "HASH_MISMATCH"
            return {
                "ok": False,
                "ref_id": ref_id,
                "error_code": "REF_HASH_MISMATCH",
                "expected_sha256": rec.sha256,
                "actual_sha256": actual_sha,
            }
        rec.status = "VERIFIED"
        return {"ok": True, "ref_id": ref_id, "error_code": None, "sha256": actual_sha}

    def validate_mandatory_references(self) -> dict[str, Any]:
        """Gate check: prevent asset generation if any mandatory reference is missing or changed."""
        mandatory = [r for r in self.references.values() if r.mandatory]
        if not mandatory:
            return {
                "ok": False,
                "error_code": "NO_MANDATORY_REFERENCES",
                "checked": 0,
                "failures": [{"error_code": "NO_MANDATORY_REFERENCES"}],
            }
        failures: list[dict[str, Any]] = []
        for rec in mandatory:
            res = self.verify_reference(rec.ref_id)
            if not res["ok"]:
                failures.append(res)
        return {
            "ok": len(failures) == 0,
            "error_code": None if not failures else "MANDATORY_REFERENCES_INVALID",
            "checked": len(mandatory),
            "failures": failures,
        }

    def verify_all_references(self) -> dict[str, Any]:
        """Verify every registered reference (mandatory and optional) against disk SHA-256."""
        results = [self.verify_reference(rid) for rid in self.references]
        failures = [r for r in results if not r["ok"]]
        return {
            "ok": len(failures) == 0,
            "error_code": None if not failures else "REFERENCE_INTEGRITY_FAILED",
            "checked": len(results),
            "verified": len(results) - len(failures),
            "missing": sum(1 for r in failures if r.get("error_code") == "REF_MISSING"),
            "hash_mismatch": sum(1 for r in failures if r.get("error_code") == "REF_HASH_MISMATCH"),
            "failures": failures,
        }

    def record_traceability(self, generated_asset_id: str, reference_ids: list[str]) -> dict[str, Any]:
        missing = [rid for rid in reference_ids if rid not in self.references]
        if missing:
            return {"ok": False, "error_code": "UNKNOWN_REFERENCE_IDS", "missing": missing}
        self.traceability[generated_asset_id] = list(reference_ids)
        self.save()
        return {"ok": True, "asset_id": generated_asset_id, "reference_ids": list(reference_ids)}

    def get_traceability(self, generated_asset_id: str) -> list[dict[str, Any]]:
        ids = self.traceability.get(generated_asset_id, [])
        return [asdict(self.references[rid]) for rid in ids if rid in self.references]
