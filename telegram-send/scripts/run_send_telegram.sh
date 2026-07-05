#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CACHE_HOME="${XDG_CACHE_HOME:-"${HOME}/.cache"}"
BASE_VENV_DIR="${TELEGRAM_SEND_VENV:-"${CACHE_HOME}/telegram-send/venv"}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
REQUIREMENTS_FILE="${TELEGRAM_SEND_REQUIREMENTS:-"${SCRIPT_DIR}/requirements.lock"}"

hash_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  else
    shasum -a 256 "$1" | awk '{print $1}'
  fi
}

LOCK_SHA="$(hash_file "${REQUIREMENTS_FILE}")"
if [[ -n "${TELEGRAM_SEND_VENV:-}" ]]; then
  VENV_DIR="${BASE_VENV_DIR}"
else
  VENV_DIR="${BASE_VENV_DIR}-${LOCK_SHA:0:12}"
fi
MARKER_FILE="${VENV_DIR}/.requirements.sha256"
OWNER_MARKER_FILE="${VENV_DIR}/.telegram-send-venv"

refuse_unsafe_venv_dir() {
  case "${VENV_DIR}" in
    ""|"/"|"${HOME}"|"${HOME}/"|".")
      echo "Refusing unsafe TELEGRAM_SEND_VENV path: ${VENV_DIR}" >&2
      exit 2
      ;;
  esac
}

if [[ ! -x "${VENV_DIR}/bin/python" ]] || [[ ! -f "${MARKER_FILE}" ]] || [[ "$(< "${MARKER_FILE}")" != "${LOCK_SHA}" ]]; then
  refuse_unsafe_venv_dir
  if [[ -d "${VENV_DIR}" ]]; then
    if [[ ! -f "${OWNER_MARKER_FILE}" ]]; then
      echo "Refusing to rebuild unmarked Telegram send venv: ${VENV_DIR}" >&2
      echo "Remove it manually or set TELEGRAM_SEND_VENV to a dedicated telegram-send venv directory." >&2
      exit 2
    fi
    rm -rf -- "${VENV_DIR}"
  fi
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
  PIP_DISABLE_PIP_VERSION_CHECK=1 "${VENV_DIR}/bin/python" -m pip install -q --require-hashes -r "${REQUIREMENTS_FILE}"
  touch "${OWNER_MARKER_FILE}"
  printf '%s\n' "${LOCK_SHA}" > "${MARKER_FILE}"
fi

exec "${VENV_DIR}/bin/python" "${SCRIPT_DIR}/send_telegram.py" "$@"
