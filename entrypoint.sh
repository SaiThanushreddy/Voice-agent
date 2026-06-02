#!/bin/bash
# ── Entrypoint: first-run setup + server start ─────────────────────────
set -euo pipefail

echo "============================================"
echo "  Pharma Voice AI Agent — starting up"
echo "============================================"

DATA_DIR="${DATA_DIR:-/app/data}"
STRUCTURED_DIR="$DATA_DIR/structured"
UNSTRUCTURED_DIR="$DATA_DIR/unstructured"
CHROMA_DIR="$DATA_DIR/chroma_db"
SALES_DB="$STRUCTURED_DIR/sales.db"
MEDICINES_CSV="$UNSTRUCTURED_DIR/medicines.csv"

# ── 1. Ensure directories ─────────────────────────────────────────────
mkdir -p "$STRUCTURED_DIR" "$UNSTRUCTURED_DIR" "$CHROMA_DIR" /app/audit_logs

# ── 2. Seed SQLite database if missing ────────────────────────────────
if [ ! -f "$SALES_DB" ]; then
    echo "[entrypoint] Sales DB not found — running setup_data..."
    if [ -f /app/archive/salesdaily.csv ]; then
        cp /app/archive/salesdaily.csv "$DATA_DIR/" 2>/dev/null || true
    fi
    python3 /app/setup_data.py || {
        echo "[entrypoint] WARNING: setup_data.py failed — SQL queries may not work"
    }
else
    echo "[entrypoint] Sales DB already exists ($SALES_DB)"
fi

# ── 3. Ingest medicines into ChromaDB if collection is empty ───────────
if [ -f "$MEDICINES_CSV" ]; then
    echo "[entrypoint] Checking ChromaDB..."
    python3 -c "
from app.rag_engine import get_collection, ingest
col = get_collection()
if col.count() == 0:
    print('[entrypoint] ChromaDB empty — ingesting medicines...')
    ingest(force=True)
else:
    print(f'[entrypoint] ChromaDB already has {col.count()} documents')
" 2>&1 || echo "[entrypoint] WARNING: ChromaDB setup failed — RAG queries may not work"
else
    echo "[entrypoint] WARNING: $MEDICINES_CSV not found — RAG disabled"
fi

# ── 4. Start the API server ────────────────────────────────────────────
echo "[entrypoint] Starting FastAPI server on 0.0.0.0:${PORT:-8000}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --log-level info
