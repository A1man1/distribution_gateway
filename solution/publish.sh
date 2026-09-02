#!/usr/bin/env bash

set -Eeuo pipefail

APP_DIR="/app"

PUBLISHER_DIR="/$APP_DIR/publisher"
PUBLISHER="$PUBLISHER_DIR/release-publisher.mjs"
CURRENT_CERT="$APP_DIR/keys/current/current.cert.pem"
CURRENT_KEY="$APP_DIR/keys/current/current.key.pem"

log() {
    echo "[publish] $*"
}


# ------------------------------------------------------------
# Validate publisher
# ------------------------------------------------------------

if [[ ! -d "$PUBLISHER_DIR" ]]; then
    echo "[publish] ERROR: publisher directory not found:"
    echo "[publish]   $PUBLISHER_DIR"
    exit 1
fi

------------------------------------------------------------
Validate signing material
------------------------------------------------------------

if [[ ! -f "$CURRENT_CERT" ]]; then
    echo "[publish] ERROR: current signing certificate not found:"
    echo "[publish]   $CURRENT_CERT"
    exit 1
fi

if [[ ! -f "$CURRENT_KEY" ]]; then
    echo "[publish] ERROR: current signing key not found:"
    echo "[publish]   $CURRENT_KEY"
    exit 1
fi

------------------------------------------------------------
Environment used by release-publisher.mjs
------------------------------------------------------------

export CURRENT_CERT_PATH="$CURRENT_CERT"
export CURRENT_KEY_PATH="$CURRENT_KEY"

# Make /app/node_modules available to Node module resolution.
export NODE_PATH="/app/node_modules"

# ------------------------------------------------------------
# Run publisher
# ------------------------------------------------------------

log "running publisher..."

cd "$PUBLISHER_DIR"

exec node "$PUBLISHER"