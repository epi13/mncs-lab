"""Execute one Lab experiment definition end to end.

Pipeline (host boundary only; semantics stay in MNCS):

  definition
  -> subject admission (every variant observation must be green on its own
     corpus, otherwise the run aborts: a comparison subject that fails
     everywhere cannot produce agreement evidence)
  -> cross-variant agreement analysis (byte comparison of returned values)
  -> controlled-pair and standing witnesses (any rejection aborts publication)
  -> digest-pinned record (+ optional Store publication sidecar)
"""

from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .common import (
    REPO,
    LabError,
    application_cli,
    find_executor,
    git_head,
    library_path,
    run,
)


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
               out_dir: Path, *, subject: tuple[str, str]) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "expected.json").write_bytes(corpus.read_bytes())
    completed = subprocess.run(
        [application_cli(), "run-app", str(REPO / "applications/execute.json"),
         "--grant-structured", "records", "--grant-process", f"executor={executor}",
         "--step-budget", "60000000", "--", executor, str(source), backend,
         "expected.json", "observations.json", *subject],
        cwd=out_dir, capture_output=True, text=True, check=False, timeout=600)
    if completed.returncode:
        raise LabError(f"{corpus.name}: observation refused: {completed.stderr[-1500:]}")
    summary = json.loads((out_dir / "observations.json").read_bytes())
    if summary.get("schema_version") != "mncs-lab.admitted-run/1":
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


def execute(definition_path: Path, *, records_dir: Path,
            evidence_dir: Path, persist: bool = False,
            store_path: Path | None = None) -> Path:
    definition = load_definition(definition_path)
    exp_id = definition["id"]
    selected = find_executor()
    program = shutil.which(selected)
    if not program:
        raise LabError(f"executor unavailable: {selected}")
    executor = str(Path(program).absolute())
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
                                    workdir / f"{variant['id']}-{module}",
                                    subject=(variant["id"], module))
                observations.append(result["observation"])
                columns.setdefault(module, []).append({"variant": variant["id"], "cases": result["cases"]})

        analysis = analyze_agreement(columns, variants, workdir)
        (workdir / "definition.json").write_bytes(json.dumps(definition).encode())
        checked = subprocess.run(
            [application_cli(), "run-app", str(REPO / "applications/prove.json"),
             "--grant-structured", "records", "--grant-process", f"executor={executor}",
             "--step-budget", "60000000", "--", executor, str(sources["mncs.lab.variants"]),
             str(sources["mncs.lab.outcome"]), "definition.json", "analysis.json", "proofs.json"],
            cwd=workdir, capture_output=True, text=True, timeout=600, check=False)
        if checked.returncode:
            raise LabError(f"native witness verification failed: {checked.stderr[-1500:]}")
        proofs = json.loads((workdir / "proofs.json").read_bytes())
        if proofs.get("schema_version") != "mncs-lab.proofs/1":
            raise LabError("unexpected witness report schema")

        bundle = {
            "definition": definition,
            "analysis": analysis,
            "observations": observations,
            "integrity_witnesses": proofs["integrity_witnesses"],
            "standing_witness": proofs["standing_witness"],
            "executed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "toolchain": {
                "executor": executor,
                "executor_version": (version.stdout.strip() or version.stderr.strip()),
                "language_revision": git_head(REPO.parent / "mncs-language"),
                "lab_revision": git_head(REPO),
                "library_path": library_path(),
            },
        }
        inputs = workdir / "inputs"
        inputs.mkdir()
        (inputs / "bundle.json").write_bytes(json.dumps(bundle).encode("utf-8"))
        sealed = subprocess.run(
            [application_cli(), "run-app", str(REPO / "applications/evidence.json"),
             "--grant-structured", "records", "--grant-fs", "catalog=inputs",
             "--step-budget", "60000000", "--", "report.json"],
            cwd=workdir, capture_output=True, text=True, timeout=600, check=False)
        if sealed.returncode:
            raise LabError(f"evidence generation failed: {sealed.stderr[-1500:]}")
        report = json.loads((workdir / "report.json").read_bytes())
        if report.get("schema_version") != "mncs-lab.evidence/1":
            raise LabError("unexpected evidence schema")
        compact = report["evidence"]
        record = json.loads("".join(report["payload"]))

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
