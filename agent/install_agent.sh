#!/usr/bin/env bash

set -Eeuo pipefail

echo "=================================================="
echo " Harbor Agent Bootstrap (Ollama)"
echo "=================================================="

export DEBIAN_FRONTEND=noninteractive
export CI=1

########################################
# Install Ollama
########################################

if command -v ollama >/dev/null 2>&1; then
    echo "[✓] Ollama already installed"
else
    echo "[*] Installing Ollama..."

    curl -fsSL https://ollama.com/install.sh | sh

    if ! command -v ollama >/dev/null 2>&1; then
        echo "[ERROR] Ollama installation failed."
        exit 1
    fi
fi

echo
echo "[✓] Ollama Version"
ollama --version

########################################
# Start Ollama Server
########################################

echo
echo "[*] Starting Ollama..."

if ! pgrep -x ollama >/dev/null 2>&1; then
    nohup ollama serve >/tmp/ollama.log 2>&1 &
fi

echo "[*] Waiting for Ollama API..."

for i in {1..30}; do
    if curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
        echo "[✓] Ollama server is ready."
        break
    fi

    if [ "$i" -eq 30 ]; then
        echo "[ERROR] Ollama failed to start."
        cat /tmp/ollama.log || true
        exit 1
    fi

    sleep 1
done

########################################
# Download Model
########################################

MODEL="qwen2.5-coder:7b"

echo
echo "[*] Checking model: $MODEL"

if ollama list | awk '{print $1}' | grep -qx "$MODEL"; then
    echo "[✓] Model already installed."
else
    echo "[*] Downloading model..."
    ollama pull "$MODEL"
fi

########################################
# Verify Model
########################################

echo
echo "[✓] Installed Models"

ollama list

echo
echo "[✓] Testing Model"

curl -s http://127.0.0.1:11434/api/generate \
    -H "Content-Type: application/json" \
    -d '{
        "model":"qwen2.5-coder:7b",
        "prompt":"Reply with exactly: OK",
        "stream":false
    }' >/tmp/ollama-test.json

cat /tmp/ollama-test.json

echo
echo "=================================================="
echo " Ollama Bootstrap Complete"
echo "=================================================="