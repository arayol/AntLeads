# Runbook: AntLeads secret management and rotation

## Prerequisites

- `sops` and `age` installed on the **operator workstation** (not required on the VPS).
- Age identity stored outside the VPS (password manager with 2FA + offline backup). Reference it with
  `export SOPS_AGE_KEY_FILE=/path/to/age-keys.txt`.
- SSH access to VPS (default alias `vps-kuma`, deploy dir `/srv/docker/antleads-test`).
- Never paste secret values in chat, tickets, shell history or Git.

## Initial setup (one-time)

1. Generate/obtain team age keypair on the operator machine:
   `age-keygen -o key.txt`; store `key.txt` in the password manager/offline backup; put only the
   `age1...` public recipient in `.sops.yaml`.
2. Create real secret values locally and encrypt them with SOPS (do not overwrite the real
   `secrets/prod.enc.yaml` with placeholders; JSON/YAML values are 64-char hex):
   ```bash
   export SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/keys.txt"
   cat > secrets/prod.yaml <<'YAML'
   SESSION_SECRET_KEY: "<new random value>"
   MCP_API_KEY: "<another random value>"
   YAML
   sops --encrypt secrets/prod.yaml > secrets/prod.enc.yaml
   rm -f secrets/prod.yaml   # or edit encrypted file with: sops secrets/prod.enc.yaml
   ```
   Never commit `secrets/prod.yaml`; it is ignored by `.gitignore`.
   Values: `SESSION_SECRET_KEY` (>=32 random bytes, e.g. `openssl rand -hex 32`),
   `MCP_API_KEY` (>=32 random bytes), optional `SESSION_SECRET_KEY_PREVIOUS` during rotation only.
   Do **not** set `SESSION_SECRET_KEY_PREVIOUS` on the first cutover from the compromised key.
3. Update VPS compose to use file-based env (`_FILE`) and Compose secrets/bind mounts (see
   `docker-compose.example.yml`) and `APP_ENV=production`; remove all secret values from
   `environment:`. Back up the old compose with `chmod 600` only during the window and delete the
   plaintext-secret backup after validation.
4. Deploy with `SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/keys.txt" ENV_NAME=prod scripts/deploy.sh`
   (run from this repo on the operator workstation). The script decrypts locally, injects root-owned
   `0400` files into `/run/antleads/secrets` on the VPS via a one-shot Docker helper (no sudo needed),
   removes any stale previous-key file, validates compose, rebuilds/recreates with `--force-recreate`,
   and fails if secret names appear in `docker inspect`/`printenv`.
5. Verify without printing secret values:
   ```bash
   docker inspect antleads-test --format '{{range .Config.Env}}{{println .}}{{end}}' | awk -F= '/^(SESSION_SECRET_KEY|MCP_API_KEY|INITIAL_PASSWORD)=/{found=1} END{exit found}'
   # expected: exit 0 (no plaintext secret env names)
   docker exec antleads-test sh -c 'for v in SESSION_SECRET_KEY MCP_API_KEY INITIAL_PASSWORD; do test -z "$(printenv "$v")" || exit 1; done'
   docker exec antleads-test stat -c '%a %U:%G %n' /run/secrets/session_secret_key /run/secrets/mcp_api_key
   # expected: 400 root:root /run/secrets/...
   curl -fsS https://lead.uplay.com.br/health
   ```
6. Rotate/invalidate old credentials: revoke old MCP keys in **Configuration → MCP**, generate new
   keys for Claude/Gemini with minimum scope and expiry, update client headers, verify old tokens
   return 401; force admin password change (see below) and change `rayol` password from the
   temporary one. The 2026-12-21 cutover revoked all pre-migration active MCP keys, so generate new
   keys after logging in with the forced password change.

> Note: `/run` is tmpfs. After a VPS reboot the secret directory is gone and `docker compose up`
> will fail closed until `scripts/deploy.sh` is run again from the operator workstation.

## Rotate `SESSION_SECRET_KEY` with dual-key (no logout)

1. Move current key value to `SESSION_SECRET_KEY_PREVIOUS` in the encrypted YAML, set a new
   `SESSION_SECRET_KEY`, set `SESSION_SECRET_KEY_PREVIOUS_EXPIRES_AT` (ISO UTC, e.g. +24h).
2. On VPS compose, add the previous secret file mount and env
   `SESSION_SECRET_KEY_PREVIOUS_FILE=/run/secrets/session_secret_key_previous` +
   `SESSION_SECRET_KEY_PREVIOUS_EXPIRES_AT=<same value>`.
3. Run `ENV_NAME=prod scripts/deploy.sh`. Existing sessions continue to validate with the previous
   key and are re-signed with the new key on use.
4. After the expiry window, remove `SESSION_SECRET_KEY_PREVIOUS*` from encrypted YAML, compose and
   re-deploy. Confirm old-key cookies are rejected.

## Rotate `MCP_API_KEY` (backend ↔ MCP service)

1. Generate new value locally, update `MCP_API_KEY` in encrypted YAML, run deploy script. Both
   `antleads` and `antleads-mcp` read the same mounted file; old key stops working after restart.
2. Revoke/rotate user-facing MCP API keys in **Configuration → MCP** as needed.

## Bootstrap admin / forgotten password

- No default password exists. Create a new admin from the VPS:
  ```bash
  docker compose -f /srv/docker/antleads-test/docker-compose.yml run --rm antleads \
    uv run --no-dev python -m apps.api.cli create-admin --username <name>
  ```
  The CLI prompts for the password interactively; the user must change it on first login.
- Existing admin `rayol` is forced to change password by `must_change_password` after this migration.

## Urgent incident (secret leaked)

1. Assume compromise: rotate `SESSION_SECRET_KEY` with dual-key (or invalidate all sessions by
   removing `SESSION_SECRET_KEY_PREVIOUS`), rotate `MCP_API_KEY`, revoke all MCP keys in the UI,
   change admin passwords; check `docker logs`/`mcp_key_usage` for abuse.
2. Remove any leaked value from non-encrypted files/history if present; re-encrypt SOPS file.
3. Redeploy via script and verify acceptance checks above.

## Lost age key recovery

- If the age identity is lost and there is no offline backup, SOPS cannot decrypt `prod.enc.yaml`.
  Recovery requires a new keypair/recipient, generating new production secret values, updating
  compose/secrets via `sops`, and redeploying (all sessions/MCP API keys invalidated). Keep the age
  identity backed up out-of-band; it must never live on the VPS or in the same backup as the compose.
