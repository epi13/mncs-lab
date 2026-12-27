"""Transport helpers for Git, the pinned executor and native Lab applications."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

LANGUAGE_REVISION_FILE = "docs/TOOLCHAIN.md"  # records the pinned revision, not the mechanism

class LabError(RuntimeError):
    pass


def application_cli() -> str:
    cli = os.environ.get("MNCS_LAB_CLI")
    if cli:
        return str(Path(cli).resolve()) if os.path.dirname(cli) else cli
    return str(REPO.parent / "mncs-language/target/release/mncs")


def find_executor() -> str:
    """Resolve the mncs compiler/executor binary (host boundary).

    Order: MNCS_EXECUTOR env, mncs-executor on PATH, sibling
    mncs-language checkout builds (release preferred). Fail closed.
    """
    override = os.environ.get("MNCS_EXECUTOR")
    if override:
        return override
    found = shutil.which("mncs-executor")
    if found:
        return found
    for profile in ("release", "debug"):
        sibling = REPO.parent / "mncs-language" / "target" / profile / "mncs"
        if sibling.is_file():
            return str(sibling)
    raise LabError(
        "no MNCS executor found: set MNCS_EXECUTOR, put mncs-executor on PATH "
        "(see docs/TOOLCHAIN.md), or check out mncs-language "
        "next to mncs-lab and build it"
    )


def library_path() -> str:
    """MNCS_LIBRARY_PATH roots for Lab suites: repo root first, then the
    native Test framework and the language library from the sibling
    checkouts (or MNCS_TEST_NATIVE / MNCS_LANGUAGE_LIBRARY overrides,
    e.g. in CI). Fail closed when a root is missing."""
    roots = [
        REPO,
        Path(os.environ.get("MNCS_TEST_NATIVE",
                            str(REPO.parent / "mncs-test" / "native"))),
        Path(os.environ.get("MNCS_LANGUAGE_LIBRARY",
                            str(REPO.parent / "mncs-language" / "library"))),
    ]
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


def run(args: list, *, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                             check=False)
