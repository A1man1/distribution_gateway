#!/usr/bin/env bash

set -Eeuo pipefail

# ============================================================
# Resolve paths relative to this script
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

ENVIRONMENT_DIR="$TASK_ROOT/environment"
GATEWAY_DIR="$ENVIRONMENT_DIR/distribution-gateway"
PUBLISHER_DIR="$ENVIRONMENT_DIR/publisher"

CURRENT_CERT="$ENVIRONMENT_DIR/app/keys/current/current.cert.pem"

GATEWAY_HOST="127.0.0.1"
GATEWAY_PORT="7070"
GATEWAY_URL="http://${GATEWAY_HOST}:${GATEWAY_PORT}"

GATEWAY_PID=""

# ============================================================
# Logging
# ============================================================

log() {
    echo "[solve] $*"
}

# ============================================================
# Cleanup
# ============================================================

cleanup() {
    if [[ -n "${GATEWAY_PID:-}" ]]; then
        log "stopping gateway (pid $GATEWAY_PID)..."

        if kill -0 "$GATEWAY_PID" 2>/dev/null; then
            kill "$GATEWAY_PID" 2>/dev/null || true

            # Give Node a moment to exit cleanly.
            for _ in {1..10}; do
                if ! kill -0 "$GATEWAY_PID" 2>/dev/null; then
                    break
                fi
                sleep 0.2
            done

            # Force kill if still alive.
            if kill -0 "$GATEWAY_PID" 2>/dev/null; then
                kill -9 "$GATEWAY_PID" 2>/dev/null || true
            fi
        fi
    fi
}

trap cleanup EXIT

# ============================================================
# Validate task layout
# ============================================================

if [[ ! -d "$ENVIRONMENT_DIR" ]]; then
    echo "[solve] ERROR: environment directory not found:"
    echo "[solve]   $ENVIRONMENT_DIR"
    exit 1
fi

if [[ ! -d "$GATEWAY_DIR" ]]; then
    echo "[solve] ERROR: distribution-gateway directory not found:"
    echo "[solve]   $GATEWAY_DIR"
    exit 1
fi

if [[ ! -d "$PUBLISHER_DIR" ]]; then
    echo "[solve] ERROR: publisher directory not found:"
    echo "[solve]   $PUBLISHER_DIR"
    exit 1
fi

if [[ ! -f "$CURRENT_CERT" ]]; then
    echo "[solve] ERROR: current signing certificate not found:"
    echo "[solve]   $CURRENT_CERT"
    exit 1
fi

# ============================================================
# Start distribution gateway
# ============================================================

export CURRENT_CERT_PATH="$CURRENT_CERT"

log "starting gateway (CURRENT_CERT_PATH=$CURRENT_CERT_PATH)..."

(
    cd "$GATEWAY_DIR"
    node server.js
) >/tmp/distribution-gateway.log 2>&1 &

GATEWAY_PID=$!

# ============================================================
# Wait for gateway
# ============================================================

GATEWAY_READY=0

for _ in {1..60}; do
    if curl -fsS "$GATEWAY_URL/healthz" >/dev/null 2>&1; then
        GATEWAY_READY=1
        break
    fi

    # Detect an early gateway crash.
    if ! kill -0 "$GATEWAY_PID" 2>/dev/null; then
        log "ERROR: gateway process exited unexpectedly."

        if [[ -f /tmp/distribution-gateway.log ]]; then
            cat /tmp/distribution-gateway.log >&2
        fi

        exit 1
    fi

    sleep 0.25
done

if [[ "$GATEWAY_READY" -ne 1 ]]; then
    log "ERROR: gateway failed to become ready."

    if [[ -f /tmp/distribution-gateway.log ]]; then
        cat /tmp/distribution-gateway.log >&2
    fi

    exit 1
fi

log "gateway is up."

# ============================================================
# Run publisher
# ============================================================

log "running publisher..."

(
    cd "$PUBLISHER_DIR"

    # Existing publisher entry point.
    node release-publisher.mjs
)

log "publisher completed successfully."