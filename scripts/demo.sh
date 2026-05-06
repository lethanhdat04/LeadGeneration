#!/usr/bin/env bash
# scripts/demo.sh — one-shot demo bootstrap.
#
# Steps:
#   1. Ensure Python venv + deps
#   2. Install dashboard deps (if needed)
#   3. Spin up Postgres in docker
#   4. Apply migrations
#   5. Run the pipeline with synthetic data (DEMO_MODE=true)
#   6. Start backend (uvicorn) and dashboard (next dev) in the background
#   7. Open the dashboard in the user's browser
#
# Stop everything with Ctrl-C — we trap and shut services down cleanly.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${ROOT}/.venv"
LOG_DIR="${ROOT}/.demo-state"
mkdir -p "${LOG_DIR}"

cyan() { printf "\033[36m%s\033[0m\n" "$*"; }
green() { printf "\033[32m%s\033[0m\n" "$*"; }
yellow() { printf "\033[33m%s\033[0m\n" "$*"; }
red() { printf "\033[31m%s\033[0m\n" "$*"; }

cleanup() {
    yellow "\nShutting down demo..."
    [[ -n "${BACKEND_PID:-}" ]] && kill "${BACKEND_PID}" 2>/dev/null || true
    [[ -n "${DASHBOARD_PID:-}" ]] && kill "${DASHBOARD_PID}" 2>/dev/null || true
    docker compose down 2>/dev/null || true
    green "Done."
}
trap cleanup EXIT INT TERM

# ----------------------------------------------------------------------
# 1. Python venv
# ----------------------------------------------------------------------
if [[ ! -d "${VENV}" ]]; then
    cyan "==> Creating Python venv at ${VENV}"
    python3 -m venv "${VENV}"
    "${VENV}/bin/pip" install --quiet --upgrade pip
    "${VENV}/bin/pip" install --quiet -e "${ROOT}/backend[dev]"
fi

# ----------------------------------------------------------------------
# 2. Dashboard deps
# ----------------------------------------------------------------------
if [[ ! -d "${ROOT}/dashboard/node_modules" ]]; then
    cyan "==> Installing dashboard deps (this is a one-time cost)"
    (cd "${ROOT}/dashboard" && npm install --silent)
fi

# ----------------------------------------------------------------------
# 3. Postgres in docker
# ----------------------------------------------------------------------
cyan "==> Starting Postgres"
(cd "${ROOT}" && docker compose up -d postgres) >/dev/null
until docker compose exec -T postgres pg_isready -U postgres -q 2>/dev/null; do
    sleep 1
done
green "Postgres ready"

# ----------------------------------------------------------------------
# 4 + 5. Migrations and pipeline
# ----------------------------------------------------------------------
cyan "==> Applying migrations"
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/leads" \
    "${VENV}/bin/python" -m src.cli migrate \
    --help > /dev/null 2>&1 || true   # warm-up so first real call has nicer output
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/leads" \
    PYTHONPATH="${ROOT}/backend" \
    "${VENV}/bin/python" -m src.cli migrate

cyan "==> Running pipeline with synthetic data (50 leads)"
DEMO_MODE=true \
    DATABASE_URL="postgresql://postgres:postgres@localhost:5432/leads" \
    PYTHONPATH="${ROOT}/backend" \
    "${VENV}/bin/python" -m src.cli demo --lead-count 50

# ----------------------------------------------------------------------
# 6. Backend + dashboard in background
# ----------------------------------------------------------------------
cyan "==> Starting backend on :8000"
(
    cd "${ROOT}/backend"
    DATABASE_URL="postgresql://postgres:postgres@localhost:5432/leads" \
        DEMO_MODE=true \
        "${VENV}/bin/python" -m src.cli serve --port 8000 \
        > "${LOG_DIR}/backend.log" 2>&1
) &
BACKEND_PID=$!

cyan "==> Starting dashboard on :3000"
(
    cd "${ROOT}/dashboard"
    NEXT_PUBLIC_API_BASE_URL="http://localhost:8000" \
        npm run dev > "${LOG_DIR}/dashboard.log" 2>&1
) &
DASHBOARD_PID=$!

# Wait for the dashboard to be reachable.
for _ in {1..40}; do
    if curl -sf http://localhost:3000 >/dev/null 2>&1; then break; fi
    sleep 1
done

# ----------------------------------------------------------------------
# 7. Open in browser
# ----------------------------------------------------------------------
green "\n=========================================="
green " Lead Pipeline demo is live"
green "=========================================="
echo "  Dashboard : http://localhost:3000"
echo "  API       : http://localhost:8000"
echo "  Logs      : ${LOG_DIR}/{backend,dashboard}.log"
echo
echo "  Press Ctrl-C to stop everything."
echo

if command -v xdg-open >/dev/null; then
    xdg-open http://localhost:3000 >/dev/null 2>&1 || true
elif command -v open >/dev/null; then
    open http://localhost:3000 >/dev/null 2>&1 || true
fi

wait
