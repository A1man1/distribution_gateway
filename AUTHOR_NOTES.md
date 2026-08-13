# AUTHOR_NOTES.md

# Firmware Release Publisher — Author Notes

**Author:** Aman Sharma  
**GitHub:** @A1man1

---

## 1. Task Overview

This task implements a firmware release publisher that reconciles build
manifest data, generates release descriptors, signs releases using the
current signing key, submits them to the distribution gateway, and records
publication receipts.

The task involves:

- build-manifest reconciliation
- release bundle generation
- deterministic release metadata
- canonical JSON generation
- CMS signing
- current signing-key usage
- distribution-gateway communication
- publication receipt persistence
- DuckDB database interaction
- idempotent publication handling
- error handling

The task is intentionally designed so that the publisher implementation is
not present in the task environment before the candidate solves the task.

---

# 2. Repository Structure

The repository separates the task environment, reference solution, and
verifier.

```text
.
├── environment/
│   ├── Dockerfile
│   ├── package.json
│   ├── distribution-gateway/
│   ├── fixtures/
│   └── reports/
│
├── solution/
│   ├── solve.sh
│   └── publisher/
│       └── release-publisher.mjs
│
├── tests/
│   ├── test.sh
│   └── test_outputs.py
│
├── instruction.md
├── task.toml
└── AUTHOR_NOTES.md

The reference implementation is kept exclusively under:

solution/

In particular:

solution/publisher/release-publisher.mjs

is the reference implementation.

There is no reference publisher implementation under:

environment/

This separation ensures that the empty-run proof evaluates the task without
the answer key already being present in the environment.

3. Runtime Path Layout

The Harbor runtime provides the task environment separately from the
solution.

The publisher reference implementation is executed from:

/solution/

The task environment is available at:

/app/environment/

The publisher therefore uses the following runtime paths:

/app/environment/releases.duckdb
/app/environment/fixtures/build_manifest.csv
/app/environment/app/keys/current/current.cert.pem
/app/environment/app/keys/current/current.key.pem

The distribution gateway is located at:

/app/environment/distribution-gateway/

The publisher communicates with the gateway through:

http://127.0.0.1:7070
4. Reference Implementation

The reference implementation consists of:

solution/solve.sh
solution/publisher/release-publisher.mjs

solve.sh is the entry point used by the verifier to execute the reference
publisher.

The JavaScript publisher performs the release publishing workflow, including
reading the manifest, creating release metadata, signing the descriptor,
submitting the release to the distribution gateway, and persisting
publication information.

The implementation uses the current signing certificate and private key
provided by the task environment.

5. Verification

The verifier is located under:

tests/

The test suite verifies:

publisher script existence
successful publisher execution
gateway availability
current signing-key metadata
database creation
manifest table creation
publications table creation
publication schema
publication receipts
valid signing-key usage
absence of UNTRUSTED_SIGNATURE
expected bundle summaries
publication status
publication count
console output
unique request tokens
idempotency
unique publication IDs
successful publication status

The expected successful state is:

PUBLISHED
6. Proof A — Empty Run

For Proof A, the reference solution/ directory was temporarily removed
before running Harbor.

The purpose of this proof is to demonstrate that the task does not pass
without the reference implementation.

Command used:
```text
harbor run --debug -p . -a oracle
Observed Harbor Output
⠴ 0/1 Running trials... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:33 -:--:--
⠧ 0:00:07 distribution_gateway__rMntPxF: starting environment...Skipping image OS validation for hb__4af1a37765ed1247bbe
⠋ 0/1 Running trials... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:38 -:--:--
  1/1 Mean: 0.000 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:01:12 0:00:00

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
Total runtime: 1m 12s
Results written to jobs/2026-08-13__06-50-41/result.json
Inspect results by running `harbor view jobs`
Share results by running `harbor upload jobs/2026-08-13__06-50-41`
```
Proof A Result
Reward: 0.0
Exceptions: 0

This confirms that the task does not pass when the reference solution is
absent.

7. Proof B — Reference Solution

After completing Proof A, the reference solution/ directory was restored.

The reference implementation was then evaluated using:
```text
harbor run --debug -p . -a oracle
Observed Harbor Output
⠧ 0/1 Running trials... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:31 -:--:--
⠧ 0:00:06 distribution_gateway__6QCnHuS: starting environment...Skipping image OS validation for hb__4af1a37765ed1247bbe
⠋ 0/1 Running trials... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:00:36 -:--:--
  1/1 Mean: 1.000 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:03:28 0:00:00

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
Total runtime: 3m 28s
Results written to jobs/2026-08-13__06-56-00/result.json
Inspect results by running `harbor view jobs`
Share results by running `harbor upload jobs/2026-08-13__06-56-00`
```
Proof B Result
Reward: 1.0
Exceptions: 0

This confirms that the reference implementation successfully solves the task
and passes the verifier.

8. Proof Summary

The required two-direction verification is:

Proof	    Environment	                Result
Proof A	    Reference solution absent	0.0
Proof B	    Reference solution present	1.0

Therefore:

Empty task  → Reward 0.0
Solved task → Reward 1.0

The two proofs demonstrate that:

The task is not trivially solved without the reference implementation.
The reference implementation successfully satisfies the verifier.
9. Submission Notes

The reference implementation must remain under:

solution/

and must not be placed inside:

environment/

The environment/ directory contains the task runtime, distribution
gateway, fixtures, and supporting dependencies.

The tests/ directory contains the automated verifier.

The final submission should retain the complete solution/ directory so
that the reference implementation is available for answer-key verification.
