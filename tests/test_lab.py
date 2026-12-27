"""Host-side tests for the Lab record machinery.

Record transport, deterministic corpora and Store isolation stay here.
Agreement and standing tests run natively in tests/lab/comparison_tests.mncs.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mncs_lab.common import canonical_bytes, digest_bytes, digest_record


def test_record_digest_ignores_itself() -> None:
    record = {"schema_version": "x", "id": "LAB-EXP-000", "tally": {"a": 1}}
    first = digest_record(record)
    record["record_digest"] = first
    assert digest_record(record) == first


def test_canonical_bytes_are_stable() -> None:
    left = {"b": [1, 2], "a": {"y": True, "x": None}}
    right = {"a": {"x": None, "y": True}, "b": [1, 2]}
    assert digest_bytes(canonical_bytes(left)) == digest_bytes(canonical_bytes(right))


def test_corpus_inventory_detects_changes(tmp_path, monkeypatch) -> None:
    import shutil

    import pytest

    from mncs_lab import check

    shutil.copytree(check.REPO / "corpora", tmp_path / "corpora")
    monkeypatch.setattr(check, "REPO", tmp_path)
    check.check_corpora()
    corpus = next((tmp_path / "corpora").glob("*.json"))
    corpus.write_bytes(corpus.read_bytes() + b" ")
    with pytest.raises(check.LabError):
        check.check_corpora()
    corpus.unlink()
    with pytest.raises(check.LabError):
        check.check_corpora()


def test_query_filters() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from mncs_lab import query

    supported = {"id": "LAB-EXP-901", "question": "q",
                 "standing": {"value": "SUPPORTED"},
                 "tally": {}, "subjects": [], "pressures": []}
    contradicted = {"id": "LAB-EXP-902", "question": "q",
                    "standing": {"value": "CONTRADICTED"},
                    "tally": {}, "subjects": [],
                    "pressures": [],
                    "agreement": {"disagreements": ["m::c"]}}
    assert query.summarize(supported)["standing"] == "SUPPORTED"
    assert query.summarize(contradicted)["id"] == "LAB-EXP-902"


def test_sidecars_are_not_records() -> None:
    from mncs_lab.query import is_record_path

    assert is_record_path(Path("experiments/records/LAB-EXP-001.json"))
    assert not is_record_path(Path("experiments/records/LAB-EXP-001.store.json"))


def test_subject_freshness_levels() -> None:
    from mncs_lab.common import REPO, digest_file, git_head, subject_freshness

    head = git_head(REPO)
    source = "mncs/lab/outcome.mncs"
    current = {"subjects": [{"repo": "mncs-lab", "source": source,
                             "revision": head, "source_digest": digest_file(REPO / source)}]}
    assert subject_freshness(current) == "current"
    moved = {"subjects": [{"repo": "mncs-lab", "source": source,
                           "revision": "0" * 40, "source_digest": digest_file(REPO / source)}]}
    assert subject_freshness(moved) == "current-content"
    changed = {"subjects": [{"repo": "mncs-lab", "source": source,
                             "revision": head, "source_digest": "sha256:dead"}]}
    assert subject_freshness(changed) == "stale"


def test_store_sidecar_check_replays_a_temporary_record_copy(monkeypatch, tmp_path) -> None:
    from mncs_lab import check

    record = tmp_path / "LAB-EXP-001.json"
    sidecar = record.with_suffix(".store.json")
    record_bytes = b'{"id":"LAB-EXP-001","record_digest":"sha256:x"}\n'
    sidecar_bytes = b'{"content_id":"stable"}\n'
    record.write_bytes(record_bytes)
    sidecar.write_bytes(sidecar_bytes)
    store_path = tmp_path / "store"
    seen = {}

    def publish(staged_record, *, store_path):
        seen["staged_record"] = staged_record
        seen["published_bytes"] = staged_record.read_bytes()
        seen["publish_store"] = store_path
        staged_record.with_suffix(".store.json").write_text("temporary")

    def verify(source_record, *, store_path):
        seen["verified_record"] = source_record
        seen["verify_store"] = store_path

    monkeypatch.setattr(check, "publish_record", publish)
    monkeypatch.setattr(check, "verify_record", verify)

    check.verify_store_sidecar(record, store_path)

    assert seen["staged_record"] != record
    assert seen["published_bytes"] == record_bytes
    assert not seen["staged_record"].exists()
    assert seen["verified_record"] == record
    assert seen["publish_store"] == seen["verify_store"] == store_path
    assert record.read_bytes() == record_bytes
    assert sidecar.read_bytes() == sidecar_bytes
