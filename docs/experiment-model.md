# Lab Experiment Model

## What Lab is

`mncs-lab` is the controlled-investigation layer for MNCS itself. It owns
**experiments**: typed, reproducible investigations with a hypothesis, exact
subjects at exact revisions, controlled variants, structured observations,
and a conclusion that preserves the distinction between what was
hypothesized, what was executed, what was observed, and what was concluded.

An experiment asks something. A test checks something. Lab never confuses
the two: experiments *invoke* tests (via `mncs-test`) and *compare*
observations, but the hypothesis/observation/conclusion record is Lab's own.

## What Lab owns

- experiment definitions (`experiments/definitions/LAB-EXP-*.json`):
  question, hypothesis with predicted standing, subjects pinned to exact
  revisions and source digests, variant dimension codes, controls,
  evaluation rule;
- comparison semantics (`mncs/lab/variants.mncs`): variant integrity —
  exactly the intended dimension differs between variants;
- outcome semantics (`mncs/lab/outcome.mncs`): the hypothesis-standing
  algebra (SUPPORTED / CONTRADICTED / INCONCLUSIVE / UNKNOWN) with
  combination that can only weaken a claim;
- session interaction policy (`mncs/lab/session.mncs`): fragment
  lifecycle, generation discipline, reset matrix — the policy a future
  compiler session API must satisfy (see LAB-PRESS-001);
- execution of definitions (`scripts/lab_run.py` → `src/mncs_lab/`):
  subject admission, integrity/standing witnesses executed in MNCS,
  digest-pinned records;
- pressure generation with reproducers (`pressure/`).

## What Lab does not own

| Concern | Owner | Lab relationship |
|---|---|---|
| planning, questions, evidence obligations | RAVEL | a RAVEL question may motivate an experiment; the record links back |
| execution orchestration, admission, resources | Forge | Lab runs definitions through canonical toolchain commands; a Provider-Protocol speaker is roadmap, not a second orchestrator |
| assertion and suite semantics | `mncs-test` | Lab suites are `test` declarations using `mncs.test.*`; Lab proves no private assertion machinery |
| diagnosis of failures | Debug | failed runs keep structured evidence (definition, variant, inputs, expected/actual, execution identity) for Debug |
| integration environments | `mncs-harness` | Lab consumes environment capability; it does not manage lifecycles |
| bounded execution substrate | Fabric / runtime | `experiment run` and `mncs test` are the execution paths |
| persistence authority | Store / Commons | records are content-addressed Store objects; pressures file to the Commons exchange |
| machine telemetry | System Monitor | Lab references resource observations; it monitors nothing |
| provenance graph | Lineage | records carry exact revision/source digests Lineage can bind |

## The canonical pipeline

```text
hypothesis/question
  -> experiment definition (typed, revision-pinned)
  -> subject admission (every variant green on its own corpus, else abort)
  -> execution (canonical toolchain: experiment run / mncs test)
  -> observations (per-variant, per-case: met, executed, returned digest)
  -> variant-integrity witness (controlled4 in MNCS; failure -> INCONCLUSIVE)
  -> agreement analysis (byte-compared returned values)
  -> standing rule -> classify witness (mncs.lab.outcome in MNCS)
  -> digest-pinned record (+ optional Store publication sidecar)
  -> pressure linkage where a gap was exposed
```

Two MNCS executions guard every record: the integrity witness and the
standing witness. If MNCS disagrees with the recorded conclusion, the run
fails closed instead of writing the record.

## Subjects must be green first

A comparison subject that fails on its own corpus cannot produce agreement
evidence: uniform failure across variants would masquerade as agreement.
The runner therefore aborts when any variant observation is not PASS with
zero unmet cases. Kernel correctness is Test's job (the `mncs test`
suites); the experiment measures cross-variant agreement only.

## Standing semantics

- SUPPORTED — every compared case agrees across variants, nothing unknown.
- CONTRADICTED — at least one case disagrees (a negative result: preserved,
  queryable, and linked so the path is not retried blindly).
- INCONCLUSIVE — the comparison could not answer (e.g. variant integrity
  failed). Never a FAIL; never support.
- UNKNOWN — execution or evidence was incomplete. Never support, never
  failure.

Combination order (in `mncs.lab.outcome`): CONTRADICTED dominates
INCONCLUSIVE dominates UNKNOWN dominates SUPPORTED. Zero observations is
UNKNOWN, never vacuous support.

## Reproducibility

A record pins: definition digest, subject revisions + source digests,
corpus digests, toolchain (executor path/version, language revision, lab
revision, library path), per-observation result digests, witness digests.
Definitions refuse to run when the checkout revision or source bytes differ
from the pin: a historical result must not silently become evidence for a
different revision. Freshness is queryable through the native freshness application; stale
records remain valid history, not current evidence.

## Queryability

Run from the Lab root with a profile 0.19 executor and sibling
`mncs-stdlib`. The first grant reads structured documents. Keep the
catalog grant pointed at the checked-in record directory. The catalog
lists top-level experiment files and excludes Store sidecars. Record IDs
must match filenames. The following commands use explicit read grants.

```bash
"$MNCS_EXECUTOR" run-app applications/query.json --grant-structured records --grant-fs catalog=experiments/records --step-budget 10000000 -- by-subject mncs.lab.variants
"$MNCS_EXECUTOR" run-app applications/freshness.json --grant-structured records --grant-fs sources=mncs/lab --step-budget 60000000 -- list - experiments/records/LAB-EXP-*.json
```

- Catalog modes are `list`, `by-subject FRAGMENT`, `negatives`, `inconclusive`,
  `pressures` and `show ID [BYTE_OFFSET]`. The fragment is case-sensitive
  and at most 64 bytes. The catalog accepts at most 64 entries. Summary
  output exceeding 1024 bytes fails closed. Use `show` for individual
  records. It returns up to 1024 original bytes starting at offset zero
  by default. Advance by bytes received until a short page or empty EOF.
  Join pages before decoding UTF-8.
- Freshness modes are `list` and `stale`. Follow the mode with a trusted
  checkout revision or `-`, then record paths. A dash makes no claim of
  revision equality. Matching source bytes yield `current-content` unless
  all local pins match the supplied HEAD. Missing or changed files are
  stale. Only Lab subjects under `mncs/lab` are inspected. More than
  256 entries or a source over 16 KiB yields unknown. Supply fewer paths
  when the output would exceed 1024 bytes.
- These projections do not certify the record digest or Store binding.
  Use the enforcement boundary for those checks.

## Adding an experiment

1. Write the definition (`experiments/definitions/LAB-EXP-NNN.json`);
   pin subject revisions to the current clean HEAD and source digests to
   current bytes (`python3 -c` sha256 or the runner's error message, which
   reports both).
2. Run `python3 scripts/lab_run.py experiments/definitions/LAB-EXP-NNN.json`.
3. On green witnesses the record lands in `experiments/records/` with
   compact evidence under `evidence/LAB-EXP-NNN/`.
4. Optionally `--persist` to publish through the embedded Store (sidecar
   `experiments/records/LAB-EXP-NNN.store.json`; the record bytes are
   never mutated by publication).
5. Link genuine gaps from `pressure/registry.md` (grounded entries with
   reproducers only).

## Test authoring notes

Every test-bearing module must `use mncs.test.suite` alongside
`mncs.test.assertions`, or the runner reports a misleading module-mismatch
error (LAB-PRESS-003). Module names mirror file paths relative to a
`MNCS_LIBRARY_PATH` root. Corpus-called functions take flat
boolean/finite/integer arguments only; keep records and arrays inside
module-internal helpers. Avoid `select()` in functions executed via
`experiment run` — use plain branches (LAB-PRESS-002).
