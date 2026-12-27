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
   (release bytes; verified before use against `docs/executor.sha256`).

The CI build compiles Store's host-side artifact with a separate immutable
Language source pin: `epi13/mncs-language@573c16a1c03c520be8700b04f861eeba82601988`.
This is the first pinned revision that provides `sha256.update_standard` and
`sha256.finalize_standard`, which Store `e489b5ab36d9a5081dc0e0790ce2fa622c1fbb69`
uses. It does not replace the Harness executor release above or change the
source revision attached to the historical Lab kernel corpus evidence.
The CI boundary replays each sidecar-backed record from an in-memory
snapshot into its isolated Store. It reopens the Store, checks the payload
and descriptor, then runs the native replay application to verify the
binding and compare the original record and sidecar bytes before and
after replay. Only explicit publication writes a sidecar.

## Verify a release download

From the Lab root, download the [Linux x86-64 executor](https://github.com/epi13/mncs-harness/releases/download/toolchain/mncs-executor-066897e/mncs-executor-linux-x86_64)
as `mncs-executor`. Run `sha256sum --check docs/executor.sha256` before making
it executable. Set `MNCS_EXECUTOR` to its absolute path.

## Executor resolution order

1. `MNCS_EXECUTOR` environment variable (explicit file path).
2. `mncs-executor` found on `PATH`.
3. A sibling `mncs-language` checkout build
   (`../mncs-language/target/{release,debug}/mncs`, developers only).
4. Otherwise fail closed with a link to this guide.

The runner and the check boundary never download anything by themselves.

## Native Test framework resolution

`mncs test` suites resolve `mncs.test.*` through `MNCS_LIBRARY_PATH`,
assembled by `mncs_lab.library_path()`:

1. this repository root (Lab kernels and suites);
2. `../mncs-test/native` (native assertions/suite semantics);
3. `../mncs-language/library` (standard library).

Every test-bearing module must `use mncs.test.suite` (see LAB-PRESS-003);
module names mirror file paths relative to a library root.

## Record queries

The query descriptors require profile 0.19 for field aliases in structured
JSON. The separate CI job builds `mncs-cli` from the Language archive at
`f06513c35583ab74258b360ca4a903d9b487f14f` with the pinned Stdlib and Test
checkouts. Use that executable for queries. The earlier executor release
supports profile 0.18 and continues to verify the original Lab experiments.
