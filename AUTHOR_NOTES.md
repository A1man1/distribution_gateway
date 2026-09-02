# AUTHOR_NOTES.md

## Task structure

This task separates the candidate environment from the reference answer.

- `environment/` contains the candidate-facing runtime environment.
- `environment/publisher/` is empty in the baseline.
- The candidate is required to implement:
  `/app/publisher/release-publisher.mjs`
- The candidate runs the publisher through:
  `npm run report`
  which invokes `node publisher/release-publisher.mjs --report`.
- `solution/publish.sh` is the reference-solution entry point used for the Oracle/reference run.
- Any reference implementation source used by `solution/publish.sh` belongs under `solution/`, not under `environment/`.
- The verifier must grade the candidate implementation in `/app` and must not read `/solution`.

## Important execution distinction

The candidate implementation and the reference solution use separate paths:

- Candidate: `/app/publisher/release-publisher.mjs`
- Reference entry point: `solution/publish.sh`

If the reference `publish.sh` invokes a reference `release-publisher.mjs`, that reference source is part of `solution/` and is not part of the baseline candidate environment.

## Baseline environment

The baseline must provide the files and directories required by the Candidate Guide, including:

- `/app/fixtures/build_manifest.csv`
- `/app/reports/publications.expected.txt`
- `/app/package.json`
- `/app/distribution-gateway/`
- `/app/keys/current/`
- `/app/keys/revoked/`
- `/app/publisher/` (empty)
- `/app/releases.duckdb` is created at runtime.

The provided distribution gateway is not modified.

## Verification

The publisher must:

- reconcile the manifest with SQL in DuckDB;
- remove exact duplicate rows;
- remove BUILD rows referenced by WITHDRAWAL `supersedes_id`;
- skip fully withdrawn bundles;
- use the current signing key;
- create detached OpenSSL CMS signatures;
- publish through the documented gateway endpoints;
- persist publication/token state in DuckDB;
- use deterministic request tokens;
- produce deterministic output sorted by `bundle_id`.

The report output must contain only the required `BUNDLE ...` status lines.

The verifier derives expected bundle results independently from the manifest and does not use `/solution`.

## Oracle proofs

- **Proof A:** baseline environment has no candidate implementation; the task must not receive a successful solution reward.


((env) ) aman@DESKTOP-OF794G5:/mnt/e/distribution_gateway$ harbor run --debug -p .
⠴ 0/1 Running trials... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:10 -:--:--
⠏ 0:00:07 distribution_gateway__Umbpyrh: starting environment...Skipping image OS validation for hb__3b52e7e549d3033d6a8⠏ 0/1 Running trials... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:15 -:--:--
  1/1 Mean: 0.000 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:31 0:00:00

adhoc • oracle
┏━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━┓
┃ Trials ┃ Exceptions ┃  Mean ┃
┡━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━┩
│      1 │          0 │ 0.000 │
└────────┴────────────┴───────┘

┏━━━━━━━━┳━━━━━━━┓
┃ Reward ┃ Count ┃
┡━━━━━━━━╇━━━━━━━┩
│ 0.0    │     1 │
└────────┴───────┘

Job Info
Total runtime: 31s
Results written to jobs/2026-09-02__10-36-06/result.json
Inspect results by running `harbor view jobs`
Share results by running `harbor upload jobs/2026-09-02__10-36-06`


- **Proof B:** the reference solution is supplied through `solution/publish.sh`; the Oracle run must complete successfully and satisfy the verifier.

((env) ) aman@DESKTOP-OF794G5:/mnt/e/distribution_gateway$ harbor run --debug -p .
⠇ 0/1 Running trials... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:06 -:--:--
⠋ 0:00:04 distribution_gateway__CoQWcps: starting environment...Skipping image OS validation for hb__d43c1be66643d2a3298⠴ 0/1 Running trials... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:11 -:--:--
  1/1 Mean: 1.000 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:32 0:00:00

adhoc • oracle
┏━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━┓
┃ Trials ┃ Exceptions ┃  Mean ┃
┡━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━┩
│      1 │          0 │ 1.000 │
└────────┴────────────┴───────┘

┏━━━━━━━━┳━━━━━━━┓
┃ Reward ┃ Count ┃
┡━━━━━━━━╇━━━━━━━┩
│ 1.0    │     1 │
└────────┴───────┘

Job Info
Total runtime: 32s
Results written to jobs/2026-09-02__10-50-04/result.json
Inspect results by running `harbor view jobs`
Share results by running `harbor upload jobs/2026-09-02__10-50-04`


The packaged repository must not contain generated runtime artifacts, `node_modules`, `.git`, logs, temporary databases, caches, or unrelated internal files.
