# mncs-lab

<!-- MNCS:generated:begin -->
## Project entry

Controlled investigations over MNCS behavior as a current MNCS application: typed experiment definitions, MNCS-native comparison and outcome semantics, Test-proven kernels, canonical execution, digest-pinned records, and grounded language/compiler pressure with reproducers.

```bash
../mncs-language/target/release/mncs test tests/lab/comparison_tests.mncs --library . --library ../mncs-test/native --library ../mncs-stdlib/library --format json
```

```bash
../mncs-language/target/release/mncs run-app applications/corpus.json --grant-fs fixtures=corpora --step-budget 120000000
```

```bash
../mncs-language/target/release/mncs run-app applications/audit.json --grant-structured records --grant-fs catalog=experiments/records --grant-fs sources=mncs --grant-fs evidence=evidence --grant-fs pressure=pressure --step-budget 60000000
```

```bash
../mncs-language/target/release/mncs run-app applications/suites.json --grant-structured records --grant-process executor=../mncs-language/target/release/mncs --step-budget 60000000 -- ../mncs-language/target/release/mncs .:../mncs-test/native:../mncs-stdlib/library
```

```bash
python3 -m src.mncs_lab.store_link
```

Declared capabilities (declarations do not establish execution health):

- `experiment-discipline/0.1` — mncs-library (experimental)

Semantic sources and ownership: `.mncs/projections.json`.
<!-- MNCS:generated:end -->

Controlled investigations over MNCS behavior, realized as a current MNCS
application: typed experiment definitions, MNCS-native comparison and
outcome semantics, Test-proven kernels, canonical execution, digest-pinned
records, and grounded language/compiler pressure with reproducers.

> **Status:** realized native slice. Lab defines experiments in JSON,
> implements their semantics in MNCS (`mncs/lab/`), proves them with
> `mncs test` suites, executes them through the canonical toolchain,
> classifies outcomes in MNCS, and persists digest-pinned records
> (optionally as Store objects). Two backend-comparison experiments are
> green across portable-WASM, research-bytecode, and Cranelift.

## Why this exists

Batch compilation is only one way to pressure a language. MNCS also needs
a place that asks controlled questions — do these backends agree? does
this hypothesis survive contact with execution? — with exact subjects at
exact revisions, and that keeps the answer reproducible after the code
moves on. `mncs-lab` is that place.

The intended relationship is:

```text
question (RAVEL obligation, RFC, or open investigation)
     │
     ▼
mncs-lab experiment definition
     │  subjects @ exact revisions, controlled variants, corpora
     ▼
canonical execution (mncs experiment run / mncs test — Forge/Fabric paths)
     │
     ▼
structured observations -> mncs.lab comparison/outcome semantics
     │
     ├─ test propositions evaluated by mncs-test (Lab asserts nothing itself)
     ├─ records persisted (files + optional Store objects)
     ├─ Debug receives structured failure evidence
     └─ gaps persist as pressures with reproducers
```

## Founding principles (kept from the bootstrap)

1. **Experiments are typed records, not scripts plus prose.** The system
   can reason about what was attempted: hypothesis, subjects, variants,
   observations, conclusion.
2. **Hypothesis is not result.** A contradicted hypothesis is preserved
   evidence, never rewritten history.
3. **INCONCLUSIVE is not FAIL; UNKNOWN is not PASS.** Incomplete evidence
   never becomes false certainty in either direction.
4. **Subjects must be green first.** A comparison subject that fails on
   its own corpus aborts the run; uniform failure is not agreement.
5. **Classification executes in MNCS.** Every record carries two MNCS
   witnesses (variant integrity, standing); disagreement fails the run
   closed instead of writing the record.
6. **The REPL is a compiler client, not a second compiler** — and until
   the compiler owns sessions, Lab ships policy, not a fake session.
7. **Cranelift is a comparison subject, not canonical semantics.**
8. **Gaps are recorded, not hidden.** Host code that substitutes for a
   missing capability is labeled and linked to a pressure entry.

## Recovered intent and classification

Historical Lab (RFCs 0001–0006, `docs/`) set out to be an interactive
compiler-session laboratory: REPL policy, JIT sessions, generations,
proof-aware introspection, pressure. Against today's architecture:

- **Enduring, now realized:** experiment discipline
  (question/hypothesis/setup/criteria/evidence/conclusion), pressure
  workflow with reproducers, generation discipline and state lifetimes as
  MNCS policy, interaction-policy-vs-mechanism split, negative-result
  preservation.
- **Migrated to canonical owners:** parsing/typing/proof/IR/lowering
  (compiler, never Lab's), assertion semantics (`mncs-test`), execution
  orchestration (Forge), persistence authority (Store/Commons), machine
  telemetry (System Monitor), provenance graph (Lineage).
- **Retained as specified-but-blocked policy:** the live interactive
  session. `mncs.lab.session` proves the lifecycle/generation/reset
  policy in MNCS today; executing it awaits a compiler session API
  (LAB-PRESS-001). Lab does not fake persistence by recompiling fragments.
- **Discarded:** general notebook ambitions, remote multi-tenant
  execution, Cranelift-as-semantics (all explicit non-goals in
  `docs/architecture.md`).

## Repository layout

```text
.
├── mncs/lab/                  # MNCS-native semantics (the canonical Lab)
│   ├── evidence.mncs          # assemble and seal the record and observation summary
│   ├── prove.mncs             # execute and verify pair and standing witnesses
│   ├── witness.mncs           # canonical executor inputs for both witness kinds
│   ├── preflight.mncs         # definition, checkout and source admission
│   ├── suites.mncs            # run and verify all four kernel suites
│   ├── audit.mncs             # record integrity and file references
│   ├── agreement.mncs         # align returns by case ID and tally outcomes
│   ├── comparison.mncs        # ordered cases, record validation and standing
│   ├── outcome.mncs           # hypothesis-standing algebra
│   ├── variants.mncs          # controlled-comparison (variant integrity)
│   ├── query.mncs             # bounded record and pressure queries
│   ├── execute.mncs           # launch and capture pinned corpus runs
│   ├── experiment.mncs       # run an admitted experiment through record sealing
│   ├── schedule.mncs          # run the variant and kernel matrix
│   ├── observation.mncs       # case admission and return digests
│   ├── replay.mncs            # Store binding and replay isolation
│   ├── publication.mncs       # Store payload and descriptor encoding
│   ├── seal.mncs              # canonical record digest and verification
│   ├── corpus.mncs            # frozen inventory and byte verification
│   ├── freshness.mncs         # source-byte checks over granted files
│   └── session.mncs           # interactive-session policy (no live session yet)
├── applications/              # native catalog, freshness, corpus and digest checks
├── tests/lab/                 # mncs test suites proving the kernels (41 kernel tests, 37 application tests)
├── corpora/                   # executable kernel corpora (frozen with SHA256SUMS)
├── experiments/
│   ├── definitions/           # typed experiment definitions (revision-pinned)
│   └── records/               # digest-pinned records + Store sidecars
├── evidence/                  # compact per-run observation summaries
├── scripts/                   # experiment launcher
├── src/mncs_lab/              # host boundary (process/filesystem only, no semantics)
├── pressure/
│   ├── registry.md            # grounded entries (LAB-PRESS-001/002/003)
│   ├── reproducers/           # minimal reproducers per entry
│   └── commons-drafts/        # exact Commons filing inputs (filed: see registry)
├── docs/
│   ├── experiment-model.md    # the canonical pipeline (start here)
│   ├── TOOLCHAIN.md           # pinned executor + library resolution
│   ├── architecture.md        # original boundary architecture (still current)
│   ├── session-model.md       # session vocabulary (realized as mncs.lab.session)
│   ├── compiler-boundary.md   # the API Lab pressures for (LAB-PRESS-001)
│   ├── interactive-surface.md # command classes (policy, not implemented surface)
│   └── language-pressure.md   # pressure categories and grounding rule
├── rfcs/                      # 0001-0006 starting hypotheses (session half still open)
└── ROADMAP.md                 # evidence-driven phases with current status
```

## Quick start

```bash
# Resolve the toolchain (explicit, digest-verified) or use a sibling checkout.
export MNCS_EXECUTOR="$PWD/../mncs-language/target/release/mncs"

# Check the frozen inventory with the profile 0.19 executor.
"$MNCS_EXECUTOR" run-app applications/corpus.json --grant-fs fixtures=corpora --step-budget 120000000

# Run the kernel suites with a Linux user systemd session.
"$MNCS_EXECUTOR" run-app applications/suites.json --grant-structured records --grant-process executor="$MNCS_EXECUTOR" --step-budget 60000000 -- "$MNCS_EXECUTOR" ".:../mncs-test/native:../mncs-stdlib/library"

# Audit the records, then replay them through the embedded Store.
../mncs-language/target/release/mncs run-app applications/audit.json --grant-structured records --grant-fs catalog=experiments/records --grant-fs sources=mncs --grant-fs evidence=evidence --grant-fs pressure=pressure --step-budget 60000000
python3 -m src.mncs_lab.store_link

# Run only from a clean checkout at the exact revision in the definition.
python3 scripts/lab_run.py experiments/definitions/LAB-EXP-001.json

# Report freshness separately with the profile 0.19 executor.
"$MNCS_EXECUTOR" run-app applications/freshness.json --grant-structured records --grant-fs sources=mncs/lab --step-budget 60000000 -- list "$(git rev-parse HEAD)" experiments/records/LAB-EXP-*.json

# Query checked-in records.
"$MNCS_EXECUTOR" run-app applications/query.json --grant-structured records --grant-fs catalog=experiments/records --step-budget 10000000 -- list
```

See [native record queries](docs/experiment-model.md#queryability) for
filtering, paging and source freshness. The historical 0.18 executor
remains pinned for the kernel experiments.

## Comparison and fixture integrity

The agreement application aligns admitted observations by case ID across
up to 256 variants. It preserves kernel order and sorts the union of case
IDs within each kernel. It accepts up to 256 case IDs per kernel and
4096 outcomes in total. A missing return occupies an empty slot.
Incomplete rows and empty tallies are UNKNOWN. A disagreement in a complete
row contradicts the hypothesis even if other rows are incomplete. Invalid
variant integrity makes the tally inconclusive. The native observation application
reads the declared corpus and the schema, status and cases from the executor
result. The native execution application launches each subject or witness
through the Linux user systemd process provider. It accepts a successful
exit within five minutes and a complete stdout capture of at most 4 MiB.
The pinned 0.1 executor emits two-space-indented JSON. The reader checks
its header and decodes the top-level cases and status from that capture,
skipping the embedded backend artifact whose hex string can exceed 1 MiB.
An unexpected header or missing case section fails the run. For an existing
result within the structured reader’s limits, the observation application
also accepts the complete file directly.
The observer accepts up to 256 cases with nonempty IDs of at most 256 bytes. A failed run, unmet
expectation, empty inventory, duplicate, missing or unexpected case stops
admission. The summary contains the execution flag and canonical digest
of each return, plus the digest of the ordered case list. When given the
variant, backend and kernel after the three file arguments, the observer
also emits the record’s observation row. It counts a matched expected
failure as met and lists its ID among the sorted unexecuted cases.

The checked-in corpora are the test inputs. Review expected values independently
before updating `corpora/SHA256SUMS`. The native inventory check requires
sorted JSON paths, lowercase digests, two spaces and LF endings. It rejects
empty inventories, manifests over 1024 bytes, more than 256 directory
entries and JSON inputs over 16 KiB each. The record and Store checks still use
Python for transport. A historical definition refuses a different checkout
revision even when the recorded source bytes still match.

## Experiment admission

The launcher takes one Git snapshot per distinct checkout and passes the
revision and tracked status in the run's `checkouts` array in subject order.
The experiment application runs the same checks as standalone preflight
on the submitted definition before scheduling. Grant `sources` read access
to `mncs/lab`. Experiment IDs must fit the catalog's `LAB-EXP-*` format in
59 bytes and cannot contain path separators or end in `.store`.
Untracked files do not invalidate an experiment. Preflight requires
matching repository names, exact revisions, clean tracked trees and matching
source bytes under the read-only `mncs/lab` grant. It rejects kernel files
over 16 KiB and accepts up to 256 subjects. The definition must describe
at least two variants with four dimension codes each.

## Experiment scheduling

The runner records the UTC start time in `executed_at`
and invokes `applications/experiment.json` with the executor path, a
`mncs-lab.run/1` input and an output path. The input supplies the repository
root and the kernel names in execution order. MNCS requires every key in
`corpora` exactly once before starting any variant. It resolves each
source from a unique subject and looks up its corpus in the definition.
The read-only `fixtures` grant points to `corpora/`. Each input must be a
direct child of that directory, with a filename of at most 64 bytes and
a size of 1 to 16,384 bytes. The native application snapshots every corpus
before launching the first variant. It sends the same bytes to each
backend on standard input and checks the results against that snapshot.

The native application passes observations,
agreement and witnesses to the record assembler in memory. Only a
successful experiment produces a report. An optional fourth argument
names a separate record file. MNCS publishes the sealed JSON payload
directly with `structured_publish` after validating the witnesses. Use
distinct relative paths in a fresh staging directory and consume both
files only after a successful exit. For both the record and compact observations, use
`applications/export.json` with all four arguments and an additional
`--grant-fs output=DIR` pointing to an empty staging directory. Export
checks the directory before execution, writes `observations.json` there
without adding envelope fields, and returns the admitted experiment ID.
The launcher copies both files unchanged after successful export.

The standalone schedule application also accepts ordered variants and
kernel tasks in a `mncs-lab.schedule/1` file.
It checks for empty or duplicated IDs and requires at least two variants
and one kernel. Each dimension is bounded at 256 entries, with at most
4,096 runs in total. The process and application budgets still apply.

The scheduler runs all kernels for each variant in declaration order.
It builds a comparison request only after every run passes observation
admission. The record keeps that execution order. The comparison uses
one column per variant for each kernel, drawn from the same results.

## Witness generation

The native witness application reads a definition and a nonzero variant
index to build the controlled-pair request. In `standing` mode it reads
the comparison report and checks the finite label against its code.
Both modes emit the executor corpus and its digest for inspection.

During a run, the native prove application sends those same bytes to the
pinned executor through standard input using Linux `/dev/stdin`. It checks
each non-baseline variant against the baseline in definition order, then
checks the standing against the observed tally. It requires a passing
result with exactly one matched case named `witness`. Only after all
checks pass does it write the ordered pairs and their corpus and result
digests together with the standing witness.

## Compact evidence

The standalone evidence application reads one execution bundle from the catalog
grant (up to 65,408 bytes). It combines the definition, analysis, observations,
witnesses, timestamp and toolchain metadata into an experiment record.
The definition digest includes extension fields. Absent pressures become
an empty list in the record. The application verifies the witness count,
agreement tally and standing before writing the record and summary together.

The summary omits backend and unexecuted case details. The record digest
covers both. The runner writes the two returned objects to their respective
record and evidence files.

## Experiment audit

The native suite launcher grants one executor and passes only the library
path to each child. It rejects timeouts, truncated reports and unsuccessful
exits. Each child has a five-minute deadline and a 1 MiB stdout limit.
CI invokes the pinned executor directly and supplies the four JSON reports
to the same native checks in outcome, comparison, variant and session order. The audit
checks the module names, full selection, nonempty totals and every verdict.
A filtered run, skipped test or inconsistent summary fails the check.
Running the audit without report arguments checks the record catalog alone.

The native audit verifies the record schema, filename, digest, agreement
counts, standing code and name, and witness results. It resolves each
source, evidence and pressure reference under a separate read-only grant.
The catalog must contain at least one experiment. The indexed catalog
supports up to 256 entries with names up to 64 bytes. Referenced files
must be regular files under the granted roots within 32 directory levels.

## Record digests

The profile 0.19 seal application verifies the records in a directory.
It reads up to 256 entries and accepts records of 1 to 65,408 bytes.
The sibling Test and Stdlib libraries supply document pages and byte helpers.
Only the root `record_digest` is excluded from the compact, key-sorted
ASCII JSON used for the digest. The fixtures under `tests/record-digests`
cover equivalent encodings and a nested field with the same name.

```bash
../mncs-language/target/release/mncs run-app applications/seal.json --grant-structured records --grant-fs catalog=experiments/records --step-budget 60000000
```

For record creation, grant a directory containing just the input JSON file
and append `-- digest` to print its 64 hexadecimal digits. Use `-- json` for an experiment
definition or witness corpus to hash all fields, including any root digest.
Set `MNCS_LAB_CLI` to override
the sibling release CLI independently of the pinned experiment executor.

## Store publication

The native publication application accepts a catalog grant containing a
single record and a relative output filename. It checks the record schema
and digest before emitting the compact payload and the original spaced
descriptor as ASCII pages. `applications/store_bytes.json` writes these
as `payload` and `descriptor` in an empty directory granted with
`--grant-fs output=DIR`. Neither file has a trailing newline. The Python
transport passes both files unchanged to the embedded Store. The native replay application checks the returned
domain and compares the descriptor and payload byte for byte. It emits
a sidecar only for a committed or duplicate write whose logical, content
and binding IDs agree with those read back from Store.
`applications/store_sidecar.json` takes the same three arguments as the
receipt command and a fresh `output` directory. It writes the verified
sidecar as newline-terminated JSON to `sidecar.json`.

Replay commits an in-memory snapshot and reopens the same Store without
calling the sidecar writer. The native replay application compares the
source and sidecar bytes before and after replay. It also checks the
experiment ID and record digest, plus the logical, content and binding
IDs returned by Store. Paths and generation numbers can differ in a fresh
Store. The native suite exercises mutation and identity failures, and the
enforcement command replays both checked-in records. The native
`replay_plan` application pairs each top-level record with its exact
`.store.json` sidecar before opening Store. It rejects catalogs with no
pairs or more than 64 entries. Unpublished records are skipped.

## Current experiments

| ID | Question | Standing |
|---|---|---|
| LAB-EXP-001 | Do portable-WASM and research-bytecode agree on Lab kernels? | SUPPORTED (42/42) |
| LAB-EXP-002 | Does the Cranelift adapter agree with the WASM baseline? | SUPPORTED (42/42) |

## Pressures

Repo-local grounded entries in `pressure/registry.md` with reproducers;
family-wide declarations in the Commons exchange:

- LAB-PRESS-001 → `MNCS-COMPILER-40CF32855108` (blocker, open): no
  compiler session API; live REPL honestly absent.
- LAB-PRESS-002 → `MNCS-LANG-BD5D650AC9D8` (major, open): `select()`
  turns green experiment suites UNKNOWN; Lab kernels use branches.
- LAB-PRESS-003 (minor, open, repo-local): missing suite import
  misreported as a module mismatch.

## What host code remains and why

Python still resolves tools and Git checkouts, supplies run metadata,
copies the native record and observations, and calls the embedded
Store for durable writes and reads. The suite and corpus launchers run
their executors through explicit MNCS process grants. Record queries,
assembly, observation admission, and Store readback checks run in MNCS.

## License

Apache-2.0. See `LICENSE`.
