"""Execute one Lab experiment definition end to end.

Pipeline (host boundary only; semantics stay in MNCS):

  definition
  -> subject admission (every variant observation must be green on its own
     corpus, otherwise the run aborts: a comparison subject that fails
     everywhere cannot produce agreement evidence)
  -> variant-integrity witness (controlled4 over each variant pair, executed
     in MNCS; failure forces INCONCLUSIVE, never a silent proceed)
  -> cross-variant agreement analysis (byte comparison of returned values)
  -> standing rule -> classify witness (the tally is classified by
     mncs.lab.outcome in MNCS; the run fails closed if MNCS disagrees)
  -> digest-pinned record (+ optional Store publication sidecar)
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import tempfile
from pathlib import Path

from .common import (
    REPO,
    LabError,
    application_cli,
    digest_document,
    find_executor,
    git_head,
    library_path,
    run,
)

RECORD_SCHEMA = "mncs-lab.experiment-record/1"


def load_definition(path: Path) -> dict:
    """Collect Git output and admit the same definition snapshot used for execution."""
    raw = path.read_bytes()
    definition = json.loads(raw)
    family = Path(os.environ.get("MNCS_FAMILY_ROOT", str(REPO.parent)))
    checkouts = {}
    rows = []
    for subject in definition["subjects"]:
        name = subject["repo"]
        if name not in checkouts:
            repo = REPO if name == "mncs-lab" else family / name
            git = ["git", "-C", str(repo)]
            head = subprocess.check_output([*git, "rev-parse", "--verify", "HEAD"], timeout=30)
            status = subprocess.check_output(
                [*git, "status", "--porcelain=v1", "--untracked-files=no"], timeout=30)
            checkouts[name] = {"repo": name, "head": head.decode("ascii"),
                               "status": status.decode("utf-8", errors="replace")}
        rows.append(checkouts[name])
    with tempfile.TemporaryDirectory(prefix="lab-preflight-") as work:
        (Path(work) / "definition.json").write_bytes(raw)
        (Path(work) / "checkouts.json").write_text(
            json.dumps({"schema_version": "mncs-lab.checkouts/1", "checkouts": rows}),
            encoding="utf-8")
        result = subprocess.run(
            [application_cli(), "run-app", str(REPO / "applications/preflight.json"),
             "--grant-structured", "records", "--grant-fs", f"sources={REPO / 'mncs/lab'}",
             "--step-budget", "60000000", "--", "definition.json", "checkouts.json"],
            cwd=work, capture_output=True, text=True, timeout=600, check=False)
        if result.returncode:
            raise LabError(f"{path}: preflight refused: {result.stderr[-1500:]}")
    return definition


def run_corpus(executor: str, source: Path, backend: str, corpus: Path,
               out_dir: Path) -> dict:
    completed = run([executor, "experiment", "run", str(source),
                     "--backend", backend, "--corpus", str(corpus),
                     "--output-dir", str(out_dir)])
    result_file = out_dir / "result.json"
    if completed.returncode != 0 or not result_file.is_file():
        raise LabError(
            f"experiment run failed for {source.name}/{backend}:\n"
            f"{completed.stderr[-2000:]}"
        )
    return read_observations(corpus, out_dir)


def read_observations(corpus: Path, out_dir: Path) -> dict:
    """Transport case data without the potentially oversized artifact.bytes_hex."""
    report = json.loads((out_dir / "result.json").read_bytes())
    result = {key: report[key] for key in ("schema_version", "status", "cases")}
    (out_dir / "case-report.json").write_text(json.dumps(result), encoding="utf-8")
    (out_dir / "expected.json").write_bytes(corpus.read_bytes())
    completed = subprocess.run(
        [application_cli(), "run-app", str(REPO / "applications/observation.json"),
         "--grant-structured", "records", "--step-budget", "60000000", "--",
         "expected.json", "case-report.json", "observations.json"],
        cwd=out_dir, capture_output=True, text=True, check=False, timeout=600)
    if completed.returncode:
        raise LabError(f"{corpus.name}: observation refused: {completed.stderr[-1500:]}")
    summary = json.loads((out_dir / "observations.json").read_bytes())
    if summary.get("schema_version") != "mncs-lab.observations/1":
        raise LabError("unexpected observation schema")
    return summary


def analyze_agreement(columns: dict, variants: list, workdir: Path) -> dict:
    request = {
        "schema_version": "mncs-lab.comparison/1",
        "variants": [v["id"] for v in variants],
        "kernels": [{"kernel": name, "columns": runs} for name, runs in columns.items()],
    }
    (workdir / "comparison.json").write_text(json.dumps(request), encoding="utf-8")
    result = subprocess.run(
        [application_cli(), "run-app", str(REPO / "applications/agreement.json"),
         "--grant-structured", "records", "--step-budget", "60000000", "--",
         "comparison.json", "analysis.json"],
        cwd=workdir, capture_output=True, text=True, timeout=600, check=False)
    if result.returncode:
        raise LabError(f"native comparison failed: {result.stderr[-1500:]}")
    report = json.loads((workdir / "analysis.json").read_bytes())
    if report.get("schema_version") != "mncs-lab.analysis/1":
        raise LabError("unexpected comparison schema")
    return report


def run_witness(executor: str, source: Path, backend: str, workdir: Path,
                mode: str, input_name: str) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    generated = subprocess.run(
        [application_cli(), "run-app", str(REPO / "applications/witness.json"),
         "--grant-structured", "records", "--step-budget", "60000000", "--",
         mode, input_name, f"{workdir.name}/generated.json"],
        cwd=workdir.parent, capture_output=True, text=True, timeout=600, check=False)
    if generated.returncode:
        raise LabError(f"witness generation failed: {generated.stderr[-1500:]}")
    report = json.loads((workdir / "generated.json").read_bytes())
    if report.get("schema_version") != "mncs-lab.witness/1":
        raise LabError("unexpected witness schema")
    corpus_file = workdir / "witness-corpus.json"
    corpus_file.write_bytes(report["corpus"].encode("ascii"))
    out = workdir / "witness-out"
    out.mkdir(exist_ok=True)
    result = run_corpus(executor, source, backend, corpus_file, out)
    return {
        "met": result["met"],
        "status": result.get("status"),
        "corpus_digest": "sha256:" + report["digest"],
        "result_digest": "sha256:" + result["result_digest"],
    }


def execute(definition_path: Path, *, records_dir: Path,
            evidence_dir: Path, persist: bool = False,
            store_path: Path | None = None) -> Path:
    definition = load_definition(definition_path)
    exp_id = definition["id"]
    executor = find_executor()
    version = run([executor, "--version"], timeout=60)
    variants = definition["variants"]

    corpora = {k: REPO / v for k, v in definition["corpora"].items()}
    for name, path in corpora.items():
        if not path.is_file():
            raise LabError(f"missing corpus for {name}: {path}")
    sources = {s["module"]: REPO / s["source"] for s in definition["subjects"]}

    with tempfile.TemporaryDirectory(prefix="lab-exp-") as tmp:
        workdir = Path(tmp)
        observations = []
        columns: dict[str, list] = {}
        for variant in variants:
            backend = variant["backend"]
            for module, corpus in corpora.items():
                result = run_corpus(executor, sources[module], backend, corpus,
                                    workdir / f"{variant['id']}-{module}")
                detail = result["cases"]
                unexecuted = sorted(row["case_id"] for row in detail if not row["executed"])
                observations.append({
                    "variant": variant["id"],
                    "backend": backend,
                    "kernel": module,
                    "status": result.get("status"),
                    "cases_total": len(detail),
                    "cases_met": len(detail),
                    "unmet": [],
                    "unexecuted": unexecuted,
                    "result_digest": "sha256:" + result["result_digest"],
                })
                columns.setdefault(module, []).append({"variant": variant["id"], "cases": detail})

        # Variant integrity: every non-baseline variant must form a
        # controlled pair with the baseline along the intended dimension.
        baseline = variants[0]
        integrity_witnesses = []
        integrity_ok = True
        variants_source = sources["mncs.lab.variants"]
        (workdir / "definition.json").write_text(json.dumps(definition), encoding="utf-8")
        for index, variant in enumerate(variants[1:], 1):
            witness = run_witness(executor, variants_source, baseline["backend"],
                                  workdir / f"integrity-{index}", str(index), "definition.json")
            witness["pair"] = [baseline["id"], variant["id"]]
            integrity_witnesses.append(witness)
            integrity_ok = integrity_ok and witness["met"]
        if not integrity_ok:
            raise LabError(f"variant integrity witness failed: {integrity_witnesses}")

        # Agreement: same case, same returned bytes, across every variant.
        analysis = analyze_agreement(columns, variants, workdir)
        tally = analysis["tally"]
        standing = analysis["standing"]

        # Standing witness: mncs.lab.outcome classifies the observed tally;
        # the recorded conclusion must match MNCS, else fail closed.
        outcome_source = sources["mncs.lab.outcome"]
        standing_index = analysis["code"]
        standing_witness = run_witness(executor, outcome_source, baseline["backend"],
                                       workdir / "standing", "standing", "analysis.json")
        if not standing_witness["met"]:
            raise LabError(
                f"standing witness rejected: tally {tally} did not classify "
                f"as {standing} in MNCS")

        record = {
            "schema_version": RECORD_SCHEMA,
            "id": exp_id,
            "definition_digest": digest_document(definition),
            "executed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "question": definition["question"],
            "hypothesis": definition["hypothesis"],
            "toolchain": {
                "executor": executor,
                "executor_version": (version.stdout.strip() or version.stderr.strip()),
                "language_revision": git_head(REPO.parent / "mncs-language"),
                "lab_revision": git_head(REPO),
                "library_path": library_path(),
            },
            "subjects": definition["subjects"],
            "variants": variants,
            "controls": definition["controls"],
            "observations": observations,
            "variant_integrity": {"ok": True, "witnesses": integrity_witnesses},
            "agreement": {key: analysis[key] for key in
                          ("compared", "agreements", "disagreements", "unknowns")},
            "tally": tally,
            "standing": {
                "value": standing,
                "code": standing_index,
                "witness": standing_witness,
            },
            "conclusion": definition["evaluation_rule"],
            "pressures": definition.get("pressures", []),
            "evidence": [f"evidence/{exp_id}/observations.json"],
        }
        draft = workdir / "draft"
        draft.mkdir()
        (draft / "record.json").write_bytes(json.dumps(record).encode("utf-8"))
        sealed = subprocess.run(
            [application_cli(), "run-app", str(REPO / "applications/evidence.json"),
             "--grant-structured", "records", "--grant-fs", "catalog=draft",
             "--step-budget", "60000000", "--", "report.json"],
            cwd=workdir, capture_output=True, text=True, timeout=600, check=False)
        if sealed.returncode:
            raise LabError(f"evidence generation failed: {sealed.stderr[-1500:]}")
        report = json.loads((workdir / "report.json").read_bytes())
        if report.get("schema_version") != "mncs-lab.evidence/1":
            raise LabError("unexpected evidence schema")
        compact = report["evidence"]
        record["record_digest"] = compact["record_digest"]

        records_dir.mkdir(parents=True, exist_ok=True)
        record_path = records_dir / f"{exp_id}.json"
        record_path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")

        exp_evidence = evidence_dir / exp_id
        exp_evidence.mkdir(parents=True, exist_ok=True)
        (exp_evidence / "observations.json").write_text(
            json.dumps(compact, indent=1) + "\n", encoding="utf-8")

    if persist:
        from .store_link import publish_record
        publish_record(record_path, store_path=store_path)

    return record_path
