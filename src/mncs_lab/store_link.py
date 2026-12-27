"""Durable experiment records through the canonical embedded Store.

The checked-in JSON record under ``experiments/records/`` stays the
reviewable source. Publication stores canonical record bytes as a
content-addressed Store object (schema ``mncs-lab.experiment-record/1``,
identity = experiment id) and writes a sidecar with the linkage. The
record itself is never mutated by publication, so its digest keeps
covering exactly what was executed.

Same identity + different bytes is an IDENTITY_CONFLICT in Store, which
is the desired behavior: a record id must not silently become evidence
for different bytes. Same bytes republished is DUPLICATE and verifies.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .common import REPO, LabError, application_cli

DOMAIN_SCHEMA = b"mncs-lab.experiment-record/1"


def default_store_path() -> Path:
    configured = os.environ.get("MNCS_LAB_STORE")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".local" / "share" / "mncs-lab" / "store"


def _store_module():
    root = Path(os.environ.get("MNCS_STORE_PYTHON",
                               str(REPO.parent / "mncs-store" / "python")))
    if not root.is_dir():
        raise LabError("sibling mncs-store checkout missing; cannot persist")
    sys.path.insert(0, str(root))
    try:
        from mncs_store.embedded import EmbeddedStore
    finally:
        sys.path.pop(0)
    return EmbeddedStore


def _publication(record: dict) -> tuple[bytes, bytes]:
    """Grant the native serializer one snapshot and a private output directory."""
    with tempfile.TemporaryDirectory(prefix="lab-publication-") as work:
        catalog = Path(work) / "input"
        catalog.mkdir()
        output = Path(work) / "output"
        output.mkdir()
        (catalog / "record.json").write_bytes(json.dumps(record).encode("utf-8"))
        result = subprocess.run(
            [application_cli(), "run-app", str(REPO / "applications/store_bytes.json"),
             "--grant-structured", "records", "--grant-fs", f"catalog={catalog}",
             "--grant-fs", f"output={output}",
             "--step-budget", "60000000", "--", "publication.json"],
            cwd=work, capture_output=True, text=True, timeout=600, check=False)
        if result.returncode:
            raise LabError(f"native publication refused: {result.stderr[-1000:]}")
        return (output / "payload").read_bytes(), (output / "descriptor").read_bytes()


def publish_record(record_path: Path, *, store_path: Path | None = None) -> Path:
    record = json.loads(record_path.read_text(encoding="utf-8"))
    sidecar = _commit(record, store_path or default_store_path())
    sidecar_path = record_path.with_suffix(".store.json")
    sidecar_path.write_bytes(sidecar)
    return sidecar_path


def _commit(record: dict, store_path: Path) -> bytes:
    """Commit a snapshot without access to the source or sidecar paths."""
    payload, descriptor = _publication(record)

    EmbeddedStore = _store_module()
    store = EmbeddedStore(store_path)
    try:
        current = store.current_generation
        result = store.put_bound_object(
            domain_schema=DOMAIN_SCHEMA,
            domain_identity=record["id"].encode("utf-8"),
            descriptor=descriptor,
            payload=payload,
            expected_generation=current,
        )
        if not result.committed:
            raise LabError(f"store publication not committed: {result.code}")
        stored = store.get_bound_object(DOMAIN_SCHEMA, record["id"].encode("utf-8"))
        commit = {
            "schema_version": "mncs-lab.commit/1",
            "store": str(store.path),
            "generation": result.generation,
            "code": str(result.code),
            "expected": _link(result, record["id"], record["record_digest"]),
            "actual": _link(stored, stored.domain_identity.decode(), record["record_digest"]),
        }
    finally:
        store.close()
    return _readback(stored, descriptor, payload, commit, publish=True)


def _link(obj, identity: str, digest: str) -> dict:
    return {"experiment": identity, "record_digest": digest, "logical_id": obj.logical_id.hex(),
            "content_id": obj.content_id.hex(), "binding_id": obj.binding_id.hex()}


def _readback(stored, descriptor: bytes, payload: bytes, evidence: dict, *,
              publish: bool = False) -> bytes | dict:
    readback = {
        "schema_version": "mncs-lab.readback/1",
        "domain": stored.domain_schema.decode("ascii"),
        "sent": {"descriptor": descriptor.decode("ascii"), "payload": payload.decode("ascii")},
        "received": {"descriptor": stored.descriptor.decode("ascii"),
                     "payload": stored.payload.decode("ascii")},
    }
    with tempfile.TemporaryDirectory(prefix="lab-replay-") as work:
        (Path(work) / "readback.json").write_bytes(json.dumps(readback).encode())
        (Path(work) / "evidence.json").write_bytes(json.dumps(evidence).encode())
        application = "store_sidecar.json" if publish else "replay.json"
        grants = []
        if publish:
            staging = Path(work) / "output"
            staging.mkdir()
            grants = ["--grant-fs", f"output={staging}"]
        output = ["receipt.json"] if publish else []
        result = subprocess.run(
            [application_cli(), "run-app", str(REPO / "applications" / application), *grants,
             "--grant-structured", "records", "--step-budget", "60000000", "--",
             "readback.json", "evidence.json", *output],
            cwd=work, capture_output=True, text=True, timeout=600, check=False)
        if result.returncode:
            raise LabError(f"native Store readback refused: {result.stderr[-1000:]}")
        if publish:
            return (staging / "sidecar.json").read_bytes()
        return evidence["expected"]


def _snapshot(path: Path) -> dict:
    return {"source": path.read_bytes().decode("utf-8"),
            "sidecar": path.with_suffix(".store.json").read_bytes().decode("utf-8")}


def replay_record(record_path: Path, store_path: Path) -> None:
    before = _snapshot(record_path)
    _commit(json.loads(before["source"]), store_path)
    _verify(record_path, store_path, before)


def verify_record(record_path: Path, *, store_path: Path | None = None) -> dict:
    return _verify(record_path, store_path or default_store_path(), _snapshot(record_path))


def _verify(record_path: Path, store_path: Path, before: dict) -> dict:
    sidecar = json.loads(before["sidecar"])
    record = json.loads(before["source"])
    payload, descriptor = _publication(record)
    EmbeddedStore = _store_module()
    store = EmbeddedStore(store_path)
    try:
        stored = store.get_bound_object(DOMAIN_SCHEMA, record["id"].encode("utf-8"))
        actual = _link(stored, stored.domain_identity.decode(), record["record_digest"])
    finally:
        store.close()
    evidence = {"schema_version": "mncs-lab.replay/1", "before": before,
                "after": _snapshot(record_path), "expected": sidecar, "actual": actual}
    return _readback(stored, descriptor, payload, evidence)


if __name__ == "__main__":
    configured = os.environ.get("MNCS_LAB_STORE")
    with tempfile.TemporaryDirectory(prefix="lab-store-check-") as work:
        store = Path(configured).expanduser() if configured else Path(work) / "store"
        plan = subprocess.run(
            [application_cli(), "run-app", str(REPO / "applications/replay_plan.json"),
             "--grant-fs", f"catalog={REPO / 'experiments/records'}",
             "--grant-structured", "records", "--step-budget", "10000000", "--", "plan.json"],
            cwd=work, capture_output=True, text=True, timeout=600, check=False)
        if plan.returncode:
            raise LabError(f"native replay selection failed: {plan.stderr[-1000:]}")
        for name in json.loads((Path(work) / "plan.json").read_bytes())["names"]:
            record = REPO / "experiments/records" / name
            replay_record(record, store)
            print(f"{record.name}: store round-trip ok")
    print("Store replay passed")
