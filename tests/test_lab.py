"""Host-side tests for the Lab record machinery.

These cover what Python owns: record digest stability, the standing rule
the checker enforces, corpus determinism, and query filters. Experiment
semantics themselves are proven in MNCS (tests/lab/*_tests.mncs); nothing
here reimplements them. Nothing here needs an executor.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mncs_lab.check import standing_for
from mncs_lab.common import (
    LabError,
    canonical_bytes,
    digest_bytes,
    digest_record,
    family_root,
    store_python_root,
)
from mncs_lab.runner import analyze_agreement, standing_for_tally


def _family_workspace(root: Path) -> Path:
    for repository in ("mncs-language", "mncs-test", "mncs-store"):
        manifest = root / repository / ".mncs" / "project.json"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({"repository": repository}), encoding="utf-8")
    return root


def test_family_root_resolves_from_linked_worktree_ancestry(monkeypatch, tmp_path) -> None:
    from mncs_lab import common

    workspace = _family_workspace(tmp_path / "Projects")
    lab_worktree = workspace / "mncs-lab" / ".worktrees" / "campaign"
    lab_worktree.mkdir(parents=True)
    monkeypatch.setattr(common, "REPO", lab_worktree)
    monkeypatch.delenv("MNCS_FAMILY_ROOT", raising=False)

    assert family_root() == workspace.resolve()
    assert store_python_root() == workspace / "mncs-store" / "python"


def test_family_root_requires_registered_direct_dependencies(monkeypatch, tmp_path) -> None:
    from mncs_lab import common

    configured = tmp_path / "dependencies"
    _family_workspace(configured)
    (configured / "mncs-test" / ".mncs" / "project.json").write_text(
        '{"repository":"different-project"}', encoding="utf-8",
    )
    monkeypatch.setattr(common, "REPO", tmp_path / "outside" / "mncs-lab")
    monkeypatch.setenv("MNCS_FAMILY_ROOT", str(configured))

    try:
        family_root()
    except LabError as exc:
        assert "registered checkouts" in str(exc)
    else:
        raise AssertionError("unregistered family dependency was accepted")


def test_standing_rule_matches_mncs_lattice() -> None:
    assert standing_for({"contradicted": 1}, True) == "CONTRADICTED"
    assert standing_for({"contradicted": 0, "unknown": 2}, True) == "UNKNOWN"
    assert standing_for({"contradicted": 0, "unknown": 0}, True) == "SUPPORTED"
    assert standing_for({"contradicted": 5, "unknown": 5}, True) == "CONTRADICTED"
    assert standing_for({"contradicted": 0, "unknown": 0}, False) == "INCONCLUSIVE"


def test_record_digest_ignores_itself() -> None:
    record = {"schema_version": "x", "id": "LAB-EXP-000", "tally": {"a": 1}}
    first = digest_record(record)
    record["record_digest"] = first
    assert digest_record(record) == first


def test_canonical_bytes_are_stable() -> None:
    left = {"b": [1, 2], "a": {"y": True, "x": None}}
    right = {"a": {"x": None, "y": True}, "b": [1, 2]}
    assert digest_bytes(canonical_bytes(left)) == digest_bytes(canonical_bytes(right))


def test_corpus_generator_is_deterministic() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import build_lab_corpora

    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        build_lab_corpora.build(Path(first))
        build_lab_corpora.build(Path(second))
        for name, _, _ in build_lab_corpora.KERNELS:
            left = (Path(first) / f"lab-{name}-corpus.json").read_text()
            right = (Path(second) / f"lab-{name}-corpus.json").read_text()
            assert left == right
            pinned = Path(__file__).resolve().parents[1] / "corpora" / f"lab-{name}-corpus.json"
            assert left == pinned.read_text(), f"corpus drift: {name}"


def _obs(met: bool = True, executed: bool = True, digest: str = "d") -> dict:
    return {"met": met, "executed": executed, "returned_digest": digest}


def test_agreement_supports_identical_returns() -> None:
    per_kernel = {"m": {"a": {"c1": _obs(digest="d1")},
                        "b": {"c1": _obs(digest="d1")}}}
    analysis = analyze_agreement(per_kernel, ["a", "b"])
    assert analysis["agreements"] == ["m::c1"]
    assert analysis["tally"]["supported"] == 1
    assert standing_for_tally(analysis["tally"]) == "SUPPORTED"


def test_disagreement_contradicts_and_is_preserved() -> None:
    # The negative-result path: a differing observation contradicts the
    # hypothesis and must survive as CONTRADICTED, never collapse.
    per_kernel = {"m": {"a": {"c1": _obs(digest="d1")},
                        "b": {"c1": _obs(digest="d2")}}}
    analysis = analyze_agreement(per_kernel, ["a", "b"])
    assert analysis["disagreements"] == ["m::c1"]
    assert analysis["tally"]["contradicted"] == 1
    assert standing_for_tally(analysis["tally"]) == "CONTRADICTED"


def test_unexecuted_case_is_unknown_not_support() -> None:
    per_kernel = {"m": {"a": {"c1": _obs()},
                        "b": {"c1": _obs(executed=False)}}}
    analysis = analyze_agreement(per_kernel, ["a", "b"])
    assert analysis["unknowns"] == ["m::c1"]
    assert standing_for_tally(analysis["tally"]) == "UNKNOWN"


def test_contradiction_dominates_unknown() -> None:
    assert standing_for_tally({"contradicted": 1, "unknown": 3}) == "CONTRADICTED"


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
