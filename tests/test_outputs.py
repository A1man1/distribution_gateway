"""
Tests for the Release Publisher task.

Author: Aman Sharma
GitHub: @A1man1
"""
"""
Tests for the Release Publisher task.

Author: Aman Sharma
GitHub: @A1man1
"""

import os
import subprocess
from pathlib import Path
from time import sleep, time

import duckdb
import pytest
import requests

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


# Harbor normally mounts:
#
# /
# ├── environment
# ├── solution
# └── tests
#
# but fall back to a repository checkout when running locally.

from pathlib import Path

from pathlib import Path
import subprocess




ROOT = Path(__file__).resolve().parents[1]

PUBLISH_SCRIPT = ROOT / "solution" / "solve.sh"

APP = Path("./")

ENVIRONMENT = APP / "environment"

DB_FILE = APP / "releases.duckdb"

GATEWAY_DIR = APP / "distribution-gateway"

CURRENT_CERT = (
    APP
    / "app"
    / "keys"
    / "current"
    / "current.cert.pem"
)

# ---------------------------------------------------------------------------
# Canonical expected outcome (MOCK VALUES)
#
# Replace these with values computed from the reference solution before
# publishing the task.
# ---------------------------------------------------------------------------

EXPECTED_BUNDLES = {
    "BND-101": {
        "artifact_count": 9,
        "total_bytes": 1201575,
    },
    "BND-102": {
        "artifact_count": 10,
        "total_bytes": 2188075,
    },
    "BND-103": {
        "artifact_count": 8,
        "total_bytes": 2079625,
    },
}

EXPECTED_STATUS = "PUBLISHED"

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

EXPECTED_LOG_KEYWORD_1 = "SIGNED KEY="
EXPECTED_LOG_KEYWORD_2 = "PUBLISHED RECEIPT="




# ---------------------------------------------------------------------------
# Gateway fixture
# ---------------------------------------------------------------------------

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
    
    
# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def run_publisher():
    return subprocess.run(
        ["bash", str(PUBLISH_SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


def connect_db():
    return duckdb.connect(str(DB_FILE))

    
    
def test_gateway_health():
    result = run_publisher()
    result = requests.get(
        "http://127.0.0.1:7070/healthz",
        timeout=5,
    )

    assert result.status_code == 200
    assert result.json()["status"] == "ok"
    
def test_current_signing_key_metadata():
    result = run_publisher()
    response = requests.get(
        "http://127.0.0.1:7070/v1/signing-key/current",
        timeout=5,
    )
# 
    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "current"
    assert body["key_id"]
    assert body["algorithm"]
    


# ---------------------------------------------------------------------------
# Basic execution
# ---------------------------------------------------------------------------

def test_publish_script_exists():
    assert PUBLISH_SCRIPT.exists()





def test_database_created():
    run_publisher()
    assert DB_FILE.exists()


# ---------------------------------------------------------------------------
# Schema validation
# ---------------------------------------------------------------------------

def test_manifest_table_exists():
    run_publisher()

    con = connect_db()

    tables = {
        row[0]
        for row in con.execute("SHOW TABLES").fetchall()
    }

    con.close()

    assert "manifest" in tables

def test_publication_receipts_exist():
    run_publisher()

    con = connect_db()

    rows = con.execute("""
        SELECT
            publication_id,
            request_token
        FROM publications
    """).fetchall()

    con.close()

    assert rows

    for publication_id, token in rows:
        assert publication_id
        assert token
        

def test_publications_table_exists():
    run_publisher()

    con = connect_db()

    tables = {
        row[0]
        for row in con.execute("SHOW TABLES").fetchall()
    }

    con.close()

    assert "publications" in tables


def test_publication_schema():
    run_publisher()

    con = connect_db()

    columns = {
        row[1]
        for row in con.execute(
            "PRAGMA table_info('publications')"
        ).fetchall()
    }

    con.close()

    assert columns == EXPECTED_PUBLICATION_COLUMNS

def test_no_untrusted_signature_status():
    run_publisher()

    con = connect_db()

    statuses = {
        row[0]
        for row in con.execute("""
            SELECT status
            FROM publications
        """).fetchall()
    }

    con.close()

    assert "UNTRUSTED_SIGNATURE" not in statuses
    

# ---------------------------------------------------------------------------
# Canonical publication verification
# ---------------------------------------------------------------------------

def test_expected_bundle_summary():
    run_publisher()

    con = connect_db()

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

    con.close()

    actual = {
        bundle: {
            "artifact_count": artifact_count,
            "total_bytes": total_bytes,
        }
        for bundle, artifact_count, total_bytes in rows
    }

    assert actual == EXPECTED_BUNDLES

def test_key_id_present():
    run_publisher()

    con = connect_db()

    key_ids = con.execute("""
        SELECT DISTINCT key_id
        FROM publications
    """).fetchall()

    con.close()

    assert len(key_ids) == 1
    assert key_ids[0][0]
    
def test_publication_status():
    run_publisher()

    con = connect_db()

    statuses = {
        row[0]
        for row in con.execute(
            "SELECT DISTINCT status FROM publications"
        ).fetchall()
    }

    con.close()

    assert statuses == {EXPECTED_STATUS}


def test_publication_count():
    run_publisher()

    con = connect_db()

    count = con.execute(
        "SELECT COUNT(*) FROM publications"
    ).fetchone()[0]

    con.close()

    assert count == len(EXPECTED_BUNDLES)


# ---------------------------------------------------------------------------
# Console output
# ---------------------------------------------------------------------------

def test_request_tokens_unique():
    run_publisher()
    run_publisher()

    con = connect_db()

    rows = con.execute("""
        SELECT request_token
        FROM publications
    """).fetchall()

    con.close()

    tokens = [r[0] for r in rows]

    assert len(tokens) == len(set(tokens))
    
# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------

def test_second_run_does_not_duplicate_publications():
    run_publisher()
    run_publisher()

    con = connect_db()

    count = con.execute(
        "SELECT COUNT(*) FROM publications"
    ).fetchone()[0]

    con.close()

    assert count == len(EXPECTED_BUNDLES)
    

def test_publication_ids_unique():
    run_publisher()

    con = connect_db()

    rows = con.execute("""
        SELECT publication_id
        FROM publications
    """).fetchall()

    con.close()

    ids = [r[0] for r in rows]

    assert len(ids) == len(set(ids))
    

def test_every_publication_is_published():
    run_publisher()

    con = connect_db()

    statuses = con.execute("""
        SELECT status
        FROM publications
    """).fetchall()

    con.close()

    assert all(status == "PUBLISHED" for (status,) in statuses)
