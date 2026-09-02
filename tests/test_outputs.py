"""
Task-specific grader for the Firmware Release Publisher task.

Author: Aman Sharma
GitHub: @A1man1

The grader intentionally does NOT access /solution.

The expected bundle results are independently derived from the build manifest
fixture rather than copied from the reference solution.
"""

import json
import tempfile
import uuid

import csv
import os
import subprocess
from pathlib import Path

import duckdb
import pytest
import requests
from time import sleep, time


# ============================================================================
# Runtime paths
# ============================================================================

# Harbor verifier container layout.
#
# /app/environment
# /tests
#
# The Oracle/reference solution under /solution is intentionally NOT used.


ROOT = Path(__file__).resolve().parents[1]

PUBLISHER_SCRIPT =  "solution" + "/publish.sh"

APP = Path("/app")

FIXTURES_DIR = APP / "fixtures"
MANIFEST_FILE = FIXTURES_DIR / "build_manifest.csv"

DB_FILE = APP / "releases.duckdb"

GATEWAY_DIR = APP / "distribution-gateway"

REPORT_FILE = APP / "reports" / "publications.expected.txt"

CURRENT_CERT = (
    APP
    / "keys"
    / "current"
    / "current.cert.pem"
)

CURRENT_KEY = (
    APP
    / "keys"
    / "current"
    / "current.key.pem"
)

REVOKED_CERT = (
    APP
    / "keys"
    / "revoked"
    / "revoked.cert.pem"
)

REVOKED_KEY = (
    APP
    / "keys"
    / "revoked"
    / "revoked.key.pem"
)


GATEWAY_URL = "http://127.0.0.1:7070"


# ============================================================================
# Expected publication schema
# ============================================================================

EXPECTED_PUBLICATION_COLUMNS = {
    "bundle_id",
    "request_token",
    "publication_id",
    "status",
    "key_id",
    "artifact_count",
    "total_bytes",
    "published_at",
}

EXPECTED_STATUS = "PUBLISHED"

# 
# gateway setup
# 


@pytest.fixture(scope="session", autouse=True)
def gateway():

    env = os.environ.copy()
    env["CURRENT_CERT_PATH"] = str(CURRENT_CERT)

    process = subprocess.Popen(
        ["node", "server.js"],
        cwd=GATEWAY_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    deadline = time() + 30

    while time() < deadline:
        try:
            r = requests.get(
                "http://127.0.0.1:7070/healthz",
                timeout=1,
            )
            if r.status_code == 200:
                break
        except requests.RequestException:
            sleep(0.25)
    else:
        process.kill()
        raise RuntimeError("Gateway failed to start")

    yield

    process.terminate()

    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
    
    
        

# ============================================================================
# Manifest helpers
# ============================================================================


def compute_expected_bundles():
    assert MANIFEST_FILE.exists(), (
        f"Missing manifest: {MANIFEST_FILE}"
    )

    with MANIFEST_FILE.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as handle:
        raw_rows = list(csv.DictReader(handle))

    assert raw_rows
    assert raw_rows[0].keys() >= {
        "entry_id",
        "bundle_id",
        "size_bytes",
        "record_type",
        "supersedes_id",
    }

    # Exact duplicate suppression.
    unique_rows = {
        tuple(sorted(row.items()))
        for row in raw_rows
    }

    rows = [
        dict(items)
        for items in unique_rows
    ]

    # Withdrawals cancel the BUILD referenced by supersedes_id.
    withdrawn_ids = {
        row["supersedes_id"]
        for row in rows
        if row["record_type"] == "WITHDRAWAL"
        and row["supersedes_id"]
    }

    # Surviving BUILD records.
    builds = [
        row
        for row in rows
        if row["record_type"] == "BUILD"
        and row["entry_id"] not in withdrawn_ids
    ]

    expected = {}

    for row in builds:
        bundle_id = row["bundle_id"]
        size_bytes = int(row["size_bytes"])

        bucket = expected.setdefault(
            bundle_id,
            {
                "artifact_count": 0,
                "total_bytes": 0,
            },
        )

        bucket["artifact_count"] += 1
        bucket["total_bytes"] += size_bytes

    return dict(sorted(expected.items()))



# ============================================================================
# Publisher execution
# ============================================================================

def run_publisher():
    env = os.environ.copy()

    env["CURRENT_CERT_PATH"] = str(CURRENT_CERT)
    env["CURRENT_KEY_PATH"] = str(CURRENT_KEY)

    return subprocess.run(
        ["npm", "run", "report"],
        cwd=APP,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def run_publisher_successfully():
    result = run_publisher()

    assert result.returncode == 0, (
        "\nPublisher failed."
        f"\n\nSTDOUT:\n{result.stdout}"
        f"\n\nSTDERR:\n{result.stderr}"
    )

    return result


# ============================================================================
# Database helpers
# ============================================================================

def connect_db():
    assert DB_FILE.exists(), (
        f"Publisher did not create database: {DB_FILE}"
    )

    return duckdb.connect(str(DB_FILE))


def get_tables(con):
    return {
        row[0]
        for row in con.execute("SHOW TABLES").fetchall()
    }


# ============================================================================
# Basic task validation
# ============================================================================

def test_manifest_exists():
    assert MANIFEST_FILE.exists()


def test_current_signing_certificate_exists():
    assert CURRENT_CERT.exists()


def test_current_signing_key_exists():
    assert CURRENT_KEY.exists()


def test_publisher_runs_successfully():
    run_publisher_successfully()


def test_database_created():
    run_publisher_successfully()

    assert DB_FILE.exists()


# ============================================================================
# Gateway validation
# ============================================================================

def test_gateway_health(gateway):
    """
    The publisher is expected to communicate with the local distribution
    gateway during execution.

    Run the publisher first so that the task's normal gateway startup
    workflow is exercised.
    """

    run_publisher_successfully()

    response = requests.get(
        f"{GATEWAY_URL}/healthz",
        timeout=5,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "ok"


def test_current_signing_key_metadata(gateway):
    run_publisher_successfully()

    response = requests.get(
        f"{GATEWAY_URL}/v1/signing-key/current",
        timeout=5,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "current"
    assert body["key_id"]
    assert body["algorithm"]


# ============================================================================
# Database schema
# ============================================================================

def test_manifest_table_exists():
    run_publisher_successfully()

    con = connect_db()

    try:
        tables = get_tables(con)
    finally:
        con.close()

    assert "manifest" in tables


def test_publications_table_exists():
    run_publisher_successfully()

    con = connect_db()

    try:
        tables = get_tables(con)
    finally:
        con.close()

    assert "publications" in tables


def test_publication_schema():
    run_publisher_successfully()

    con = connect_db()

    try:
        columns = {
            row[1]
            for row in con.execute(
                "PRAGMA table_info('publications')"
            ).fetchall()
        }
    finally:
        con.close()

    assert columns == EXPECTED_PUBLICATION_COLUMNS


# ============================================================================
# Publication validation
# ============================================================================

def test_publication_receipts_exist():
    run_publisher_successfully()

    con = connect_db()

    try:
        rows = con.execute(
            """
            SELECT
                publication_id,
                request_token
            FROM publications
            """
        ).fetchall()
    finally:
        con.close()

    assert rows

    for publication_id, request_token in rows:
        assert publication_id
        assert request_token


def test_publication_status():
    run_publisher_successfully()

    con = connect_db()

    try:
        statuses = {
            row[0]
            for row in con.execute(
                """
                SELECT DISTINCT status
                FROM publications
                """
            ).fetchall()
        }
    finally:
        con.close()

    assert statuses == {EXPECTED_STATUS}


def test_no_untrusted_signature():
    run_publisher_successfully()

    con = connect_db()

    try:
        statuses = {
            row[0]
            for row in con.execute(
                """
                SELECT DISTINCT status
                FROM publications
                """
            ).fetchall()
        }
    finally:
        con.close()

    assert "UNTRUSTED_SIGNATURE" not in statuses


# ============================================================================
# Independent fixture-based verification
# ============================================================================

def test_publications_match_manifest():
    """
    Recompute the expected bundle summary directly from the fixture and
    compare it with the publisher's database output.
    """

    expected = compute_expected_bundles()

    run_publisher_successfully()

    con = connect_db()

    try:
        rows = con.execute(
            """
            SELECT
                bundle_id,
                artifact_count,
                total_bytes
            FROM publications
            ORDER BY bundle_id
            """
        ).fetchall()
    finally:
        con.close()

    actual = {
        bundle_id: {
            "artifact_count": artifact_count,
            "total_bytes": total_bytes,
        }
        for (
            bundle_id,
            artifact_count,
            total_bytes,
        ) in rows
    }

    assert actual == expected


def test_publication_count_matches_manifest():
    expected = compute_expected_bundles()

    run_publisher_successfully()

    con = connect_db()

    try:
        count = con.execute(
            "SELECT COUNT(*) FROM publications"
        ).fetchone()[0]
    finally:
        con.close()

    assert count == len(expected)


def test_key_id_present():
    run_publisher_successfully()

    con = connect_db()

    try:
        key_ids = con.execute(
            """
            SELECT DISTINCT key_id
            FROM publications
            """
        ).fetchall()
    finally:
        con.close()

    assert len(key_ids) == 1
    assert key_ids[0][0]


def test_every_publication_is_published():
    run_publisher_successfully()

    con = connect_db()

    try:
        statuses = con.execute(
            """
            SELECT status
            FROM publications
            """
        ).fetchall()
    finally:
        con.close()

    assert statuses
    assert all(
        status == EXPECTED_STATUS
        for (status,) in statuses
    )


# ============================================================================
# Identity and idempotency
# ============================================================================

def test_request_tokens_are_unique():
    run_publisher_successfully()

    con = connect_db()

    try:
        rows = con.execute(
            """
            SELECT request_token
            FROM publications
            """
        ).fetchall()
    finally:
        con.close()

    tokens = [row[0] for row in rows]

    assert tokens
    assert len(tokens) == len(set(tokens))


def test_publication_ids_are_unique():
    run_publisher_successfully()

    con = connect_db()

    try:
        rows = con.execute(
            """
            SELECT publication_id
            FROM publications
            """
        ).fetchall()
    finally:
        con.close()

    publication_ids = [row[0] for row in rows]

    assert publication_ids
    assert len(publication_ids) == len(set(publication_ids))


def test_second_run_is_idempotent():
    expected = compute_expected_bundles()

    first = run_publisher_successfully()
    assert first.returncode == 0

    con = connect_db()

    try:
        before = con.execute(
            "SELECT COUNT(*) FROM publications"
        ).fetchone()[0]
    finally:
        con.close()

    second = run_publisher_successfully()
    assert second.returncode == 0

    con = connect_db()

    try:
        after = con.execute(
            "SELECT COUNT(*) FROM publications"
        ).fetchone()[0]
    finally:
        con.close()

    assert before == len(expected)
    assert after == len(expected)
    assert before == after


def test_publication_data_remains_consistent_after_second_run():
    expected = compute_expected_bundles()

    run_publisher_successfully()
    run_publisher_successfully()

    con = connect_db()

    try:
        rows = con.execute(
            """
            SELECT
                bundle_id,
                artifact_count,
                total_bytes,
                status
            FROM publications
            ORDER BY bundle_id
            """
        ).fetchall()
    finally:
        con.close()

    actual = {
        bundle_id: {
            "artifact_count": artifact_count,
            "total_bytes": total_bytes,
            "status": status,
        }
        for (
            bundle_id,
            artifact_count,
            total_bytes,
            status,
        ) in rows
    }

    expected_with_status = {
        bundle_id: {
            **values,
            "status": EXPECTED_STATUS,
        }
        for bundle_id, values in expected.items()
    }

    assert actual == expected_with_status
    
    

# descriptor = canonical JSON signature  = detached CMS PEM request_token = string

def canonical_json(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def create_cms_signature(
    descriptor: dict,
    key_path: Path,
    cert_path: Path,
):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        descriptor_file = tmp / "descriptor.json"
        signature_file = tmp / "signature.pem"

        descriptor_file.write_text(
            canonical_json(descriptor),
            encoding="utf-8",
        )

        result = subprocess.run(
            [
                "openssl",
                "cms",
                "-sign",
                "-binary",
                "-in",
                str(descriptor_file),
                "-signer",
                str(cert_path),
                "-inkey",
                str(key_path),
                "-out",
                str(signature_file),
                "-outform",
                "PEM",
                "-md",
                "sha256",
                "-nodetach",
            ],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 0, result.stderr

        return signature_file.read_text(encoding="utf-8")
    

def test_gateway_accepts_current_key_signature(gateway):
    descriptor = {
        "bundle_id": "TEST-CURRENT-KEY",
        "artifact_count": 1,
        "total_bytes": 123,
    }

    signature = create_cms_signature(
        descriptor,
        CURRENT_KEY,
        CURRENT_CERT,
    )

    request_token = f"test-current-{uuid.uuid4()}"

    response = requests.post(
        "http://127.0.0.1:7070/v1/publications",
        json={
            "descriptor": canonical_json(descriptor),
            "signature": signature,
            "request_token": request_token,
        },
        timeout=5,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["publication_id"]
    assert body["request_token"] == request_token
    assert body["status"] == "PUBLISHED"
    descriptor = {
        "bundle_id": "TEST-CURRENT-KEY",
        "artifact_count": 1,
        "total_bytes": 123,
    }

    signature = create_cms_signature(
        descriptor,
        CURRENT_KEY,
        CURRENT_CERT,
    )

    request_token = f"test-current-{uuid.uuid4()}"

    response = requests.post(
        "http://127.0.0.1:7070/v1/publications",
        json={
            "descriptor": canonical_json(descriptor),
            "signature": signature,
            "request_token": request_token,
        },
        timeout=5,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["publication_id"]
    assert body["request_token"] == request_token
    assert body["status"] == "PUBLISHED"
    
    
def test_report_output_is_deterministic():
    first = run_publisher()
    second = run_publisher()

    assert first.returncode == 0
    assert second.returncode == 0

    def normalize(output):
        lines = []

        for line in output.splitlines():
            if "PUBLISHED RECEIPT=" in line:
                prefix = line.split("PUBLISHED RECEIPT=", 1)[0]
                suffix = line.split(" TOKEN=", 1)[1]
                line = (
                    prefix
                    + "PUBLISHED RECEIPT=<masked> TOKEN="
                    + suffix
                )

            lines.append(line)

        return lines

    assert normalize(first.stdout) == normalize(second.stdout)


def test_report_output_matches_golden():
    result = run_publisher_successfully()

    assert REPORT_FILE.exists(), (
        f"Missing golden report: {REPORT_FILE}"
    )

    expected_lines = [
        line.strip()
        for line in REPORT_FILE.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    actual_lines = [
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip()
    ]

    # The shell wrapper may emit operational messages.
    # The actual publisher report consists of BUNDLE lines.
    report_lines = [
        line
        for line in actual_lines
        if line.startswith("BUNDLE ")
    ]

    assert report_lines, (
        "Publisher produced no BUNDLE report lines.\n"
        f"STDOUT:\n{result.stdout}"
    )

    def normalize(line):
        if "PUBLISHED RECEIPT=" in line:
            prefix, remainder = line.split(
                "PUBLISHED RECEIPT=",
                1,
            )

            if " TOKEN=" in remainder:
                _, suffix = remainder.split(
                    " TOKEN=",
                    1,
                )

                return (
                    prefix
                    + "PUBLISHED RECEIPT=<masked> TOKEN="
                    + suffix
                )

        return line

    assert [normalize(line) for line in report_lines] == [
        normalize(line)
        for line in expected_lines
    ]


def test_console_output_contains_signing_and_publication():
    result = run_publisher_successfully()

    assert "SIGNED KEY=" in result.stdout
    assert "PUBLISHED RECEIPT=" in result.stdout
    
    