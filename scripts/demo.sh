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
# Host port the demo Postgres binds to. Default 54322 to avoid colliding
# with a system Postgres on 5432. Override with PG_HOST_PORT=5432.
export PG_HOST_PORT="${PG_HOST_PORT:-54322}"
DATABASE_URL="postgresql://postgres:postgres@localhost:${PG_HOST_PORT}/leads"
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
#
# Debian/Ubuntu ship a minimal `python3` that lacks ensurepip; in that
# case `python3 -m venv` fails. We fall back to creating a venv without
# pip and bootstrapping pip via get-pip.py so the user doesn't have to
# `apt install python3-venv` to run the demo.
# ----------------------------------------------------------------------
ensure_venv() {
    if "${VENV}/bin/python" -m pip --version >/dev/null 2>&1; then
        return 0
    fi
    if python3 -m venv "${VENV}" 2>/dev/null; then
        return 0
    fi
    yellow "==> ensurepip unavailable on this Python; bootstrapping pip manually"
    rm -rf "${VENV}"
    python3 -m venv --without-pip "${VENV}"
    local get_pip=/tmp/get-pip-$$.py
    if command -v curl >/dev/null; then
        curl -fsSL https://bootstrap.pypa.io/get-pip.py -o "${get_pip}"
    elif command -v wget >/dev/null; then
        wget -q https://bootstrap.pypa.io/get-pip.py -O "${get_pip}"
    else
        red "ERROR: need curl or wget to bootstrap pip, or apt install python3-venv"
        exit 1
    fi
    "${VENV}/bin/python" "${get_pip}" --quiet
    rm -f "${get_pip}"
}

if [[ ! -d "${VENV}" ]] || ! "${VENV}/bin/python" -m pip --version >/dev/null 2>&1; then
    cyan "==> Creating Python venv at ${VENV}"
    ensure_venv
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
# Detect host-port collision before docker tries (and gives a worse error).
# bash's /dev/tcp lets us probe without lsof/netcat.
if (echo > "/dev/tcp/127.0.0.1/${PG_HOST_PORT}") 2>/dev/null; then
    red "==> ERROR: host port ${PG_HOST_PORT} is already in use."
    yellow "    Something else is bound to that port (another Postgres? a previous demo run?)."
    yellow "    Either stop it, or pick a different port:"
    yellow "        PG_HOST_PORT=15432 make demo"
    exit 1
fi

cyan "==> Starting Postgres on host port ${PG_HOST_PORT}"
(cd "${ROOT}" && docker compose up -d postgres) >/dev/null
until docker compose exec -T postgres pg_isready -U postgres -q 2>/dev/null; do
    sleep 1
done
green "Postgres ready"

# ----------------------------------------------------------------------
# 4 + 5. Migrations and pipeline
# ----------------------------------------------------------------------
cyan "==> Applying migrations"
DATABASE_URL="${DATABASE_URL}" \
    PYTHONPATH="${ROOT}/backend" \
    "${VENV}/bin/python" -m src.cli migrate

cyan "==> Running pipeline with synthetic data (50 leads)"
DEMO_MODE=true \
    DATABASE_URL="${DATABASE_URL}" \
    PYTHONPATH="${ROOT}/backend" \
    "${VENV}/bin/python" -m src.cli demo --lead-count 50

# ----------------------------------------------------------------------
# 6. Backend + dashboard in background
# ----------------------------------------------------------------------
cyan "==> Starting backend on :8000"
(
    cd "${ROOT}/backend"
    DATABASE_URL="${DATABASE_URL}" \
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
