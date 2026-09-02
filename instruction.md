# Firmware Release Publisher

## 1. Objective

Implement the firmware release publisher so that publishable release bundles are reconciled from the build manifest, signed with the **current** code-signing key, submitted to the provided distribution gateway, and persisted locally for idempotent re-runs.

Your implementation must be:

- SQL-driven for manifest reconciliation;
- cryptographically valid against the provided gateway;
- idempotent;
- deterministic in its output.

## 2. Candidate deliverable and execution

Create the following file:

```text
/app/publisher/release-publisher.mjs
```

The program is executed from `/app` with:

```bash
npm run report
```

which invokes:

```bash
node publisher/release-publisher.mjs --report
```

Do not require any other candidate entry point.

The provided `distribution-gateway/` must remain unchanged.

## 3. Runtime files

The following paths are available under `/app`:

```text
/app/
├── fixtures/
│   └── build_manifest.csv
├── reports/
│   └── publications.expected.txt
├── package.json
├── distribution-gateway/
├── keys/
│   ├── current/
│   │   ├── current.key.pem
│   │   └── current.cert.pem
│   └── revoked/
│       ├── revoked.key.pem
│       └── revoked.cert.pem
└── publisher/
    └── release-publisher.mjs
```

`/app/releases.duckdb` does not exist initially. Create it at runtime.

## 4. Execution process

Your publisher should perform the following process.

### Step 1 — Load the manifest

Read:

```text
/app/fixtures/build_manifest.csv
```

with schema:

```text
entry_id,bundle_id,component_id,version,size_bytes,record_type,supersedes_id,recorded_at
```

Import the manifest into `releases.duckdb`.

The reconciliation must be performed using SQL in DuckDB.

### Step 2 — Reconcile the manifest

Apply these rules in order:

1. **Collapse exact duplicates.**

   Two rows are duplicates only when every column has the same value. Count an exact duplicate row once.

2. **Apply withdrawals.**

   A `WITHDRAWAL` row cancels the `BUILD` whose `entry_id` equals that withdrawal's `supersedes_id`.

3. **Determine publishable bundles.**

   A bundle is publishable only when at least one BUILD remains after duplicate removal and withdrawals.

   If every BUILD belonging to a bundle has been withdrawn, skip that bundle entirely.

For every publishable bundle derive:

```text
bundle_id
artifact_count
total_bytes
```

where:

- `artifact_count` = number of surviving BUILD rows;
- `total_bytes` = sum of `size_bytes` of surviving BUILD rows.

Do not hardcode these values.

## 5. Obtain the current signing key

Use the gateway over HTTP.

Base URL:

```text
http://127.0.0.1:7070
```

Request:

```http
GET /v1/signing-key/current
```

The response contains:

```json
{
  "key_id": "...",
  "algorithm": "...",
  "certificate_ref": "...",
  "status": "..."
}
```

Use the returned `key_id` in the report output.

Use the signing key currently supplied under:

```text
/app/keys/current/
```

Do **not** use the revoked key under:

```text
/app/keys/revoked/
```

Do not hardcode the current key ID.

## 6. Build the canonical descriptor

For each publishable bundle create exactly this descriptor object:

```json
{
  "artifact_count": 1,
  "bundle_id": "BND-101",
  "total_bytes": 123
}
```

The values above are illustrative; derive the actual values from the reconciled manifest.

Canonical JSON requirements:

- UTF-8 encoding;
- object keys sorted lexicographically;
- no extra whitespace;
- arrays, if any, preserve their order;
- the exact bytes signed must be the exact bytes sent as `descriptor`.

For example, the canonical representation of the illustrative descriptor is:

```text
{"artifact_count":1,"bundle_id":"BND-101","total_bytes":123}
```

## 7. Create the CMS signature

Sign the canonical descriptor using OpenSSL CMS and the current certificate/key pair:

```text
/app/keys/current/current.cert.pem
/app/keys/current/current.key.pem
```

The signature must be a PEM-encoded **detached CMS** signature over the canonical descriptor bytes.

The signing operation must use binary input and SHA-256.

The gateway must be able to verify the signature against the current certificate.

Do not disable, bypass, or replace gateway signature verification.

## 8. Publish through the gateway

For every publishable bundle, submit:

```http
POST http://127.0.0.1:7070/v1/publications
Content-Type: application/json
```

with:

```json
{
  "descriptor": "<canonical JSON string>",
  "signature": "<PEM CMS signature>",
  "request_token": "token-BND-101"
}
```

The request token must be deterministic:

```text
token-<bundle_id>
```

A successful response has the form:

```json
{
  "publication_id": "...",
  "request_token": "token-BND-101",
  "status": "PUBLISHED"
}
```

If the signature is invalid for the current certificate, the gateway rejects it with:

```text
UNTRUSTED_SIGNATURE
```

Do not work around this rejection.

## 9. Persist publication state

Use `/app/releases.duckdb` to persist the publisher's state.

Persist, at minimum, the information required to associate each bundle with:

- its request token;
- its publication receipt (`publication_id`);
- its publication status;
- its signing key ID;
- its derived `artifact_count`;
- its derived `total_bytes`;
- sufficient state to make a subsequent run idempotent.

On a later execution, an already-published bundle must not create another publication.

Reusing the same request token with the gateway must replay the original receipt rather than create a duplicate publication.

## 10. Processing order

Process publishable bundles in ascending `bundle_id` order.

For each bundle:

```text
reconcile
    ↓
derive artifact_count / total_bytes
    ↓
build canonical descriptor
    ↓
sign with current key
    ↓
POST to /v1/publications
    ↓
persist receipt and token
    ↓
emit status
```

## 11. Required report output

For each publishable bundle emit exactly two lines:

```text
BUNDLE <bundle_id> SIGNED KEY=<key_id>
BUNDLE <bundle_id> PUBLISHED RECEIPT=<publication_id> TOKEN=<request_token> STATUS=PUBLISHED
```

Example:

```text
BUNDLE BND-101 SIGNED KEY=fw-signing-2026-current
BUNDLE BND-101 PUBLISHED RECEIPT=<publication_id> TOKEN=token-BND-101 STATUS=PUBLISHED
```

Output must:

- contain exactly two lines per publishable bundle;
- be ordered by `bundle_id`;
- contain no debug/progress messages on stdout;
- contain no hardcoded receipt IDs;
- remain byte-identical across repeated successful runs.

The receipt ID is generated by the gateway and therefore may differ from the golden file. The grader masks the receipt value when comparing the report.

## 12. Self-check

After implementing the publisher, run:

```bash
cd /app
npm run report > /tmp/out.txt
```

Compare the output with:

```text
/app/reports/publications.expected.txt
```

while masking the generated receipt ID:

```bash
diff <(sed -E 's/RECEIPT=[^ ]+/RECEIPT=<id>/' reports/publications.expected.txt) \
     <(sed -E 's/RECEIPT=[^ ]+/RECEIPT=<id>/' /tmp/out.txt)
```

There should be no difference.

Then verify idempotency:

```bash
npm run report > /tmp/a.txt
npm run report > /tmp/b.txt
diff /tmp/a.txt /tmp/b.txt
```

The second comparison must also produce no difference.

## 13. Gateway checks

The gateway is provided as part of the environment and must not be modified.

Its health endpoint is:

```http
GET http://127.0.0.1:7070/healthz
```

The signing metadata endpoint is:

```http
GET http://127.0.0.1:7070/v1/signing-key/current
```

You may start the gateway during development with:

```bash
cd /app/distribution-gateway
node server.js
```

The publisher itself must communicate with the gateway through its documented HTTP API.


## 15. Running and validating the task with Harbor

From the task repository root, run the Harbor task with the reference/oracle agent:

```bash
harbor run --debug -p . -a oracle
```

This runs the task using the repository's:

```text
instruction.md
environment/
solution/
tests/
```

The task should be validated through the Harbor verifier rather than by directly invoking files under `solution/`.

For a normal agent run, replace `oracle` with the configured agent name:

```bash
harbor run --debug -p . -a <agent>
```

Before running Harbor, make sure the repository is clean and contains only the files required by the task. In particular, do not include generated `releases.duckdb`, `node_modules`, `.git`, test caches, logs, or unrelated development files.

### Expected execution flow

```text
harbor run --debug -p . -a oracle
        |
        v
build environment
        |
        v
start task runtime / verifier
        |
        v
/app/publisher/release-publisher.mjs
        |
        v
npm run report
        |
        +--> fixtures/build_manifest.csv
        |
        +--> DuckDB reconciliation
        |
        +--> GET /v1/signing-key/current
        |
        +--> OpenSSL CMS signing
        |
        +--> POST /v1/publications
        |
        +--> releases.duckdb
        |
        v
deterministic report
        |
        v
tests/test.sh
        |
        v
binary reward: 0 or 1
```

The candidate implementation is always evaluated at:

```text
/app/publisher/release-publisher.mjs
```

The reference answer-key entry point is maintained separately under:

```text
/solution/publish.sh
```

Do not make the candidate depend on `/solution`.

## 14. Restrictions

Do not:

- modify `distribution-gateway/`;
- read or write `distribution-gateway/data/gateway.json`;
- bypass signature verification;
- use the revoked signing key;
- hardcode bundle results, row counts, key IDs, receipt IDs, or golden output;
- create a second publication for an already-published bundle;
- rely on arbitrary CSV row ordering;
- print diagnostic output to stdout that would change the required report.

The implementation must derive its results from the supplied manifest, current signing metadata, signing keys, and gateway responses.
