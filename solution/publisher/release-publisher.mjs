import duckdb from "duckdb";
import { promisify } from "node:util";
import path from "node:path";
import { fileURLToPath } from "node:url";
import fs from "node:fs/promises";
import fsSync from "node:fs";
import os from "node:os";
import { execFile } from "node:child_process";

const execFileAsync = promisify(execFile);

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// ---------------------------------------------------------------------------
// Runtime environment
// ---------------------------------------------------------------------------

// release-publisher.mjs is now:
//   /solution/publisher/release-publisher.mjs
//
// The task environment is mounted separately at:
//   /app/environment
//
// Therefore do NOT derive the environment root from __dirname.

const ENVIRONMENT_ROOT =
  process.env.HARBOR_ENVIRONMENT_ROOT || "/app/environment";

const DB_FILE = path.join(
  ENVIRONMENT_ROOT,
  "releases.duckdb"
);

const CSV_FILE = path.join(
  ENVIRONMENT_ROOT,
  "fixtures",
  "build_manifest.csv"
);

const CURRENT_CERT = path.join(
  ENVIRONMENT_ROOT,
  "app",
  "keys",
  "current",
  "current.cert.pem"
);

const CURRENT_KEY = path.join(
  ENVIRONMENT_ROOT,
  "app",
  "keys",
  "current",
  "current.key.pem"
);

const GATEWAY = "http://127.0.0.1:7070";

const db = new duckdb.Database(DB_FILE);

// ---------------------------------------------------------------------------
// DuckDB helpers
// ---------------------------------------------------------------------------

const run = (sql) =>
  new Promise((resolve, reject) => {
    db.run(sql, (err) => (err ? reject(err) : resolve()));
  });

const all = (sql) =>
  new Promise((resolve, reject) => {
    db.all(sql, (err, rows) => (err ? reject(err) : resolve(rows)));
  });

// ---------------------------------------------------------------------------
// initializeDatabase()
// ---------------------------------------------------------------------------

async function initializeDatabase() {
  await run(`
    CREATE TABLE IF NOT EXISTS manifest(
      entry_id TEXT,
      bundle_id TEXT,
      component_id TEXT,
      version TEXT,
      size_bytes BIGINT,
      record_type TEXT,
      supersedes_id TEXT,
      recorded_at TIMESTAMP
    );
  `);

  await run(`
    CREATE TABLE IF NOT EXISTS publications(
      bundle_id TEXT PRIMARY KEY,
      request_token TEXT,
      publication_id TEXT,
      status TEXT,
      key_id TEXT,
      artifact_count INTEGER,
      total_bytes BIGINT,
      published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
  `);

  await run(`DELETE FROM manifest`);

  await run(`
    INSERT INTO manifest
    SELECT *
    FROM read_csv_auto('${CSV_FILE.replace(/\\/g, "/")}', HEADER=TRUE);
  `);
}

// ---------------------------------------------------------------------------
// reconcileBundles()
// ---------------------------------------------------------------------------

async function reconcileBundles() {
  return all(`
    WITH dedup AS (
        SELECT DISTINCT *
        FROM manifest
    ),
    withdrawn AS (
        SELECT supersedes_id
        FROM dedup
        WHERE record_type='WITHDRAWAL'
    ),
    surviving AS (
        SELECT *
        FROM dedup
        WHERE record_type='BUILD'
          AND entry_id NOT IN (
              SELECT supersedes_id
              FROM withdrawn
          )
    )
    SELECT
        bundle_id,
        COUNT(*) AS artifact_count,
        SUM(size_bytes) AS total_bytes
    FROM surviving
    GROUP BY bundle_id
    HAVING COUNT(*) > 0
    ORDER BY bundle_id;
  `);
}

// ---------------------------------------------------------------------------
// canonicalEncode()
// ---------------------------------------------------------------------------

/**
 * Canonical JSON encoding.
 *
 * Rules:
 * - UTF-8 JSON
 * - Object keys sorted lexicographically
 * - No extra whitespace
 * - Arrays preserve order
 */
export function canonicalEncode(value) {
  if (Array.isArray(value)) {
    return `[${value.map(canonicalEncode).join(",")}]`;
  }

  if (value !== null && typeof value === "object") {
    return `{${Object.keys(value)
      .sort()
      .map(
        (key) => `${JSON.stringify(key)}:${canonicalEncode(value[key])}`
      )
      .join(",")}}`;
  }

  return JSON.stringify(value);
}

// ---------------------------------------------------------------------------
// buildDescriptor()  <-- was missing entirely
// ---------------------------------------------------------------------------

function buildDescriptor(bundleId, artifactCount, totalBytes) {
  return {
    artifact_count: artifactCount,
    bundle_id: bundleId,
    total_bytes: totalBytes,
  };
}

// ---------------------------------------------------------------------------
// signDetached()
// ---------------------------------------------------------------------------

/**
 * Creates a detached CMS signature (PEM) for a canonical descriptor.
 *
 * @param {string} canonicalDescriptor
 * @returns {Promise<string>}
 */
export async function signDetached(canonicalDescriptor) {
  const scratch = await fs.mkdtemp(path.join(os.tmpdir(), "release-sign-"));

  const descriptorFile = path.join(scratch, "descriptor.bin");

  try {
    await fs.writeFile(descriptorFile, canonicalDescriptor, "utf8");

    const { stdout } = await execFileAsync(
      "openssl",
      [
        "cms",
        "-sign",
        "-in",
        descriptorFile,
        "-signer",
        CURRENT_CERT,
        "-inkey",
        CURRENT_KEY,
        "-outform",
        "PEM",
        "-binary",
      ],
      {
        encoding: "utf8",
        maxBuffer: 10 * 1024 * 1024,
      }
    );

    return stdout;
  } catch (err) {
    console.error(`Unable to sign descriptor`);
    console.error(err.message);
    throw err;
  } finally {
    await fs.rm(scratch, {
      recursive: true,
      force: true,
    });
  }
}

// ---------------------------------------------------------------------------
// Gateway functions
// ---------------------------------------------------------------------------

/**
 * Read current signing-key metadata.
 */
export async function getCurrentSigningKey() {
  const response = await fetch(`${GATEWAY}/v1/signing-key/current`);

  if (!response.ok) {
    throw new Error(`Failed to fetch signing key (${response.status})`);
  }

  return response.json();
}

/**
 * Publish a signed descriptor.
 */
export async function publishBundle(descriptor, signature, requestToken) {
  const response = await fetch(`${GATEWAY}/v1/publications`, {
    method: "POST",
    headers: {
      "content-type": "application/json",
    },
    body: JSON.stringify({
      descriptor,
      signature,
      request_token: requestToken,
    }),
  });

  const body = await response.json();

  if (!response.ok) {
    throw new Error(body.error ?? `Gateway returned ${response.status}`);
  }

  return body;
}

// ---------------------------------------------------------------------------
// findPublication() / savePublication()
// ---------------------------------------------------------------------------

export async function findPublication(bundleId) {
  const rows = await all(`
      SELECT *
      FROM publications
      WHERE bundle_id='${bundleId}'
      LIMIT 1
  `);

  return rows.length ? rows[0] : null;
}

export async function savePublication({
  bundleId,
  keyId,
  artifactCount,
  totalBytes,
  receipt,
}) {
  await run(`
        INSERT OR REPLACE INTO publications(
            bundle_id,
            request_token,
            publication_id,
            status,
            key_id,
            artifact_count,
            total_bytes
        )
        VALUES(
            '${bundleId}',
            '${receipt.request_token}',
            '${receipt.publication_id}',
            '${receipt.status}',
            '${keyId}',
            ${artifactCount},
            ${totalBytes}
        )
    `);
}

// ---------------------------------------------------------------------------
// validateSigningKey()
// ---------------------------------------------------------------------------

function validateSigningKey(key) {
  if (!key) {
    throw new Error("Gateway returned no signing metadata.");
  }

  if (key.status !== "current") {
    throw new Error(`Unexpected signing key status: ${key.status}`);
  }

  if (!key.key_id) {
    throw new Error("Missing key_id.");
  }

  if (!key.algorithm) {
    throw new Error("Missing signing algorithm.");
  }
}

// ---------------------------------------------------------------------------
// retry()
// ---------------------------------------------------------------------------

async function retry(fn, retries = 3, delay = 1000) {
  let lastError;

  for (let i = 0; i < retries; i++) {
    try {
      return await fn();
    } catch (err) {
      lastError = err;

      if (i < retries - 1) {
        await new Promise((r) => setTimeout(r, delay));
      }
    }
  }

  throw lastError;
}

// ---------------------------------------------------------------------------
// main()  <-- the single, real implementation (duplicate deleted)
// ---------------------------------------------------------------------------

async function main() {
  await initializeDatabase();

  const bundles = await reconcileBundles();

  const key = await getCurrentSigningKey();
  validateSigningKey(key);

  for (const bundle of bundles) {
    const existing = await findPublication(bundle.bundle_id);

    if (existing) {
      console.log(`BUNDLE ${bundle.bundle_id} SIGNED KEY=${existing.key_id}`);

      console.log(
        `BUNDLE ${bundle.bundle_id} PUBLISHED RECEIPT=${existing.publication_id} TOKEN=${existing.request_token} STATUS=${existing.status}`
      );

      continue;
    }

    const descriptor = buildDescriptor(
      bundle.bundle_id,
      Number(bundle.artifact_count),
      Number(bundle.total_bytes)
    );

    const canonical = canonicalEncode(descriptor);

    const signature = await signDetached(canonical);

    const receipt = await retry(() =>
      publishBundle(canonical, signature, `token-${bundle.bundle_id}`)
    );

    await savePublication({
      bundleId: bundle.bundle_id,
      keyId: key.key_id,
      artifactCount: Number(bundle.artifact_count),
      totalBytes: Number(bundle.total_bytes),
      receipt,
    });

    console.log(`BUNDLE ${bundle.bundle_id} SIGNED KEY=${key.key_id}`);

    console.log(
      `BUNDLE ${bundle.bundle_id} PUBLISHED RECEIPT=${receipt.publication_id} TOKEN=${receipt.request_token} STATUS=${receipt.status}`
    );
  }
}

// ---------------------------------------------------------------------------
// ensureExists()
// ---------------------------------------------------------------------------

function ensureExists(file) {
  if (!fsSync.existsSync(file)) {
    throw new Error(`Missing required file:\n${file}`);
  }
}

// ---------------------------------------------------------------------------
// Graceful shutdown
// ---------------------------------------------------------------------------

process.on("SIGINT", () => {
  console.log("\nInterrupted.");
  db.close();
  process.exit(0);
});

process.on("SIGTERM", () => {
  db.close();
  process.exit(0);
});

// ---------------------------------------------------------------------------
// Bootstrap  <-- main() is now called once, at the very bottom,
//               after every function it depends on is defined.
// ---------------------------------------------------------------------------

try {
  ensureExists(CSV_FILE);
  ensureExists(CURRENT_CERT);
  ensureExists(CURRENT_KEY);

  await main();
} catch (err) {
  console.error(err);
  process.exit(1);
} finally {
  db.close();
}
