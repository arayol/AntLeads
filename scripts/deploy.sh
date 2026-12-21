#!/usr/bin/env bash
# Deploy AntLeads with secrets decrypted from SOPS on the operator workstation
# and injected over SSH into a tmpfs directory on the VPS (/run/antleads/secrets).
# Requirements: sops, age identity available locally (SOPS_AGE_KEY_FILE), ssh access.
set -euo pipefail

ENV_NAME="${ENV_NAME:-prod}"
REMOTE_HOST="${REMOTE_HOST:-vps-kuma}"
REMOTE_DIR="${REMOTE_DIR:-/srv/docker/antleads-test}"
SECRETS_DIR_REMOTE="${SECRETS_DIR_REMOTE:-/run/antleads/secrets}"
ENC_FILE="secrets/${ENV_NAME}.enc.yaml"
AGE_KEY="${SOPS_AGE_KEY_FILE:-$HOME/.config/sops/age/keys.txt}"

fail() { echo "deploy error: $*" >&2; exit 1; }

command -v sops >/dev/null 2>&1 || fail "sops is not installed on the operator machine"
command -v ssh >/dev/null 2>&1 || fail "ssh is not installed"
[ -f "$AGE_KEY" ] || fail "age identity not found at $AGE_KEY (set SOPS_AGE_KEY_FILE; keep it outside the VPS)"
[ -f "$ENC_FILE" ] || fail "encrypted secrets file not found: $ENC_FILE"
grep -q 'sops:' "$ENC_FILE" || fail "$ENC_FILE is not SOPS-encrypted; encrypt it with the team's age recipient first"

TMP_DIR="$(mktemp -d "${TMPDIR:-/dev/shm}/antleads-secrets.XXXXXX" 2>/dev/null || mktemp -d)"
cleanup() { rm -rf "$TMP_DIR"; }
trap cleanup EXIT INT TERM

extract_secret() {
  local key="$1" out="$2"
  if sops -d --extract "[\"$key\"]" "$ENC_FILE" >"$out" 2>/dev/null; then
    chmod 600 "$out"
    return 0
  fi
  rm -f "$out"
  return 1
}

extract_secret SESSION_SECRET_KEY "$TMP_DIR/session_secret_key" || fail "SESSION_SECRET_KEY missing from $ENC_FILE"
extract_secret MCP_API_KEY "$TMP_DIR/mcp_api_key" || fail "MCP_API_KEY missing from $ENC_FILE"
extract_secret SESSION_SECRET_KEY_PREVIOUS "$TMP_DIR/session_secret_key_previous" || true

# Upload over SSH stdin (no secrets in argv). Files live on tmpfs, mode 0400.
ssh "$REMOTE_HOST" "sudo install -d -m 0700 -o root -g root '$SECRETS_DIR_REMOTE'"
for file in session_secret_key mcp_api_key session_secret_key_previous; do
  if [ -f "$TMP_DIR/$file" ]; then
    ssh "$REMOTE_HOST" "sudo tee '$SECRETS_DIR_REMOTE/$file' >/dev/null && sudo chown root:root '$SECRETS_DIR_REMOTE/$file' && sudo chmod 0400 '$SECRETS_DIR_REMOTE/$file'" <"$TMP_DIR/$file"
  else
    ssh "$REMOTE_HOST" "sudo rm -f '$SECRETS_DIR_REMOTE/$file'"
  fi
done

ssh "$REMOTE_HOST" "cd '$REMOTE_DIR' && docker compose up -d --build"
echo "Deploy finished. Secrets remain only in $SECRETS_DIR_REMOTE (tmpfs, root:root 0400)."
