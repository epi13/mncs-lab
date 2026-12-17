# MNCS toolchain pin

Lab executes real MNCS through the canonical toolchain; it never invents
its own. Three identities (never conflate them):

1. **Source toolchain revision** (compiler+executor source):
   `epi13/mncs-language`
   `066897e97a8499a25ea33611d47cc7a4fcdc2b48`
   (full immutable SHA — all Lab kernel corpora PASS on the wasm and
   bytecode backends with this revision; EXP-002 additionally covers the
   Cranelift adapter).
2. **Executor release:** `toolchain/mncs-executor-066897e`
   (`mncs-executor-linux-x86_64`), published from `mncs-harness`. Lab
   consumes the family's pinned distribution instead of publishing a
   second executor binary.
3. **Executor digest:**
   `sha256:4387bae352b68020a83edbbb312794522a76c9f618cc7548a8f68384c63ecb40`
   (release bytes; verified before use by
   `scripts/fetch_mncs_executor.py`).

The CI build compiles Store's host-side artifact with a separate immutable
Language source pin: `epi13/mncs-language@573c16a1c03c520be8700b04f861eeba82601988`.
This is the first pinned revision that provides `sha256.update_standard` and
`sha256.finalize_standard`, which Store `e489b5ab36d9a5081dc0e0790ce2fa622c1fbb69`
uses. It does not replace the Harness executor release above or change the
source revision attached to the historical Lab kernel corpus evidence.
The CI boundary replays each sidecar-backed record from a temporary copy into
its isolated Store before checking the existing sidecar. This verifies the
current Store round-trip from exact record bytes without rewriting tracked
records or depending on state left by a previous run.

## Executor resolution order

1. `MNCS_EXECUTOR` environment variable (explicit file path).
2. `mncs-executor` found on `PATH`.
3. A build under the registered `mncs-language` checkout in the explicit or
   bounded family root (`target/{release,debug}/mncs`, developers only).

`MNCS_FAMILY_ROOT` binds the dependency workspace in CI and container runs.
Local checkouts resolve it by checking at most four ancestors from the Lab
checkout for direct `mncs-language`, `mncs-test`, and `mncs-store` checkouts
whose `.mncs/project.json` identities match their repository names. This
bounded lookup works from linked Lab worktrees without scanning the workspace
or assuming that `.worktrees` is the family root.
4. Otherwise fail closed pointing at `scripts/fetch_mncs_executor.py`.

The runner and the check boundary never download anything by themselves.

## Native Test framework resolution

`mncs test` suites resolve `mncs.test.*` through `MNCS_LIBRARY_PATH`,
assembled by `mncs_lab.library_path()`:

1. this repository root (Lab kernels and suites);
2. `MNCS_TEST_NATIVE` or the registered `mncs-test/native` dependency;
3. `MNCS_LANGUAGE_LIBRARY` or the registered `mncs-language/library` dependency.

Every test-bearing module must `use mncs.test.suite` (see LAB-PRESS-003);
module names mirror file paths relative to a library root.
