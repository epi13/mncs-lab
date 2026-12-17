"""Shared host-boundary helpers for mncs-lab.

Host code in this package owns only legitimate process/filesystem
concerns: locating the executor, invoking it, hashing bytes, reading git
state, and moving JSON records. All experiment semantics (standing
combination, variant integrity, session policy) live in MNCS under
``mncs/lab/`` and are proven by ``mncs test`` suites. Nothing here
reimplements them.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FAMILY_REPOSITORIES = ("mncs-language", "mncs-test", "mncs-store")
FAMILY_ROOT_ANCESTOR_LIMIT = 4

LANGUAGE_REVISION_FILE = "docs/TOOLCHAIN.md"  # records the pinned revision, not the mechanism

STANDING_CODES = {"SUPPORTED": 0, "CONTRADICTED": 1, "INCONCLUSIVE": 2, "UNKNOWN": 3}
CODE_STANDINGS = {v: k for k, v in STANDING_CODES.items()}


class LabError(RuntimeError):
    pass


def _registered_family_root(candidate: Path) -> bool:
    """Return whether ``candidate`` contains the exact direct dependencies."""
    if candidate.is_symlink() or not candidate.is_dir():
        return False
    for repository in FAMILY_REPOSITORIES:
        checkout = candidate / repository
        metadata = checkout / ".mncs"
        manifest = metadata / "project.json"
        if (checkout.is_symlink() or not checkout.is_dir()
                or metadata.is_symlink() or manifest.is_symlink()):
            return False
        try:
            identity = json.loads(manifest.read_text(encoding="utf-8")).get("repository")
        except (OSError, UnicodeError, json.JSONDecodeError):
            return False
        if identity != repository:
            return False
    return True


def family_root() -> Path:
    """Resolve the registered MNCS family root from an explicit or bounded path.

    ``MNCS_FAMILY_ROOT`` is the preferred CI/container binding. Local linked
    worktrees may discover the family root by checking at most four ancestors;
    every candidate must contain the exact Language, Test, and Store project
    identities. No recursive workspace scan or unverified sibling is used.
    """
    configured = os.environ.get("MNCS_FAMILY_ROOT")
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_symlink():
            raise LabError("MNCS_FAMILY_ROOT must be a direct workspace directory")
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            raise LabError(f"MNCS_FAMILY_ROOT is unavailable: {candidate}") from exc
        if not _registered_family_root(resolved):
            raise LabError(
                "MNCS_FAMILY_ROOT must contain direct registered checkouts for "
                + ", ".join(FAMILY_REPOSITORIES)
            )
        return resolved

    candidates = [REPO.parent, *REPO.parents[:FAMILY_ROOT_ANCESTOR_LIMIT]]
    seen: set[Path] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve(strict=True)
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if _registered_family_root(resolved):
            return resolved
    raise LabError(
        "MNCS family dependencies were not found in the bounded checkout ancestry; "
        "set MNCS_FAMILY_ROOT to the workspace containing "
        + ", ".join(FAMILY_REPOSITORIES)
    )


def store_python_root() -> Path:
    """Return the explicitly bound Store Python package root."""
    configured = os.environ.get("MNCS_STORE_PYTHON")
    if configured:
        return Path(configured).expanduser()
    return family_root() / "mncs-store" / "python"


def canonical_bytes(record: dict) -> bytes:
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def digest_file(path: Path) -> str:
    return digest_bytes(path.read_bytes())


def digest_record(record: dict) -> str:
    """Content digest of a record excluding its own ``record_digest`` field."""
    clone = {k: v for k, v in record.items() if k != "record_digest"}
    return digest_bytes(canonical_bytes(clone))


def find_executor() -> str:
    """Resolve the mncs compiler/executor binary (host boundary).

    Order: MNCS_EXECUTOR env, mncs-executor on PATH, then a build under the
    registered Language checkout in the explicit or bounded family root
    (release preferred). Fail closed.
    """
    override = os.environ.get("MNCS_EXECUTOR")
    if override:
        return override
    found = shutil.which("mncs-executor")
    if found:
        return found
    try:
        language = family_root() / "mncs-language"
    except LabError:
        language = None
    if language is not None:
        for profile in ("release", "debug"):
            binary = language / "target" / profile / "mncs"
            if binary.is_file():
                return str(binary)
    raise LabError(
        "no MNCS executor found: set MNCS_EXECUTOR, put mncs-executor on PATH "
        "(python3 scripts/fetch_mncs_executor.py), or set MNCS_FAMILY_ROOT to "
        "a workspace containing the registered mncs-language checkout and build it"
    )


def library_path() -> str:
    """MNCS_LIBRARY_PATH roots for Lab suites: repo root first, then the
    native Test framework and the language library from the sibling
    checkouts (or MNCS_TEST_NATIVE / MNCS_LANGUAGE_LIBRARY overrides,
    e.g. in CI). Fail closed when a root is missing."""
    family = None
    if not (os.environ.get("MNCS_TEST_NATIVE") and
            os.environ.get("MNCS_LANGUAGE_LIBRARY")):
        family = family_root()
    roots = [REPO]
    roots.append(Path(os.environ["MNCS_TEST_NATIVE"]) if os.environ.get("MNCS_TEST_NATIVE")
                 else family / "mncs-test" / "native")
    roots.append(Path(os.environ["MNCS_LANGUAGE_LIBRARY"])
                 if os.environ.get("MNCS_LANGUAGE_LIBRARY")
                 else family / "mncs-language" / "library")
    missing = [str(r) for r in roots if not r.is_dir()]
    if missing:
        raise LabError(f"missing MNCS library roots: {missing}")
    return os.pathsep.join(str(r) for r in roots)


def git_head(repo: Path) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    )
    return completed.stdout.strip()


def subject_freshness(record: dict) -> str | None:
    """How current an experiment record is against this checkout.

    ``current``: revisions pinned == HEAD. ``current-content``: revisions
    moved but every pinned subject's bytes are unchanged, so the evidence
    still describes identical code. ``stale``: a subject changed and the
    experiment should be rerun before its conclusion is cited as current.
    """
    try:
        current = git_head(REPO)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None
    subjects = [s for s in record.get("subjects", []) if s.get("repo") == "mncs-lab"]
    if not subjects:
        return None
    for subject in subjects:
        source = REPO / subject["source"]
        try:
            if not source.is_file() or digest_file(source) != subject.get("source_digest"):
                return "stale"
        except OSError:
            return "stale"
    if all(s.get("revision") == current for s in subjects):
        return "current"
    return "current-content"


def git_dirty(repo: Path) -> bool:
    completed = subprocess.run(
        ["git", "-C", str(repo), "status", "--short"],
        capture_output=True, text=True, check=True,
    )
    tracked = [line for line in completed.stdout.splitlines()
               if not line.startswith("??")]
    return bool(tracked)


def run(args: list, *, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                             check=False)
