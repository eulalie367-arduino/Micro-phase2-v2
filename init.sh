#!/bin/bash
# init.sh - Start the Acropolis Dashboard Service
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SERVICE_DIR="$SCRIPT_DIR/services/dashboard-service"

echo "=== Acropolis Dashboard Service ==="
echo "Installing dependencies..."
pip install -q -r "$SERVICE_DIR/requirements.txt" 2>/dev/null || pip3 install -q -r "$SERVICE_DIR/requirements.txt" 2>/dev/null

echo "Starting dashboard service on port 3000..."
cd "$SERVICE_DIR"
python main.py
