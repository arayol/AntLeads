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
2. Create real secret values locally and encrypt:
   ```bash
   cp secrets/prod.enc.yaml secrets/prod.yaml   # edit placeholders with new random values
   sops --encrypt --in-place secrets/prod.enc.yaml
   rm secrets/prod.yaml
   ```
   Values: `SESSION_SECRET_KEY` (>=32 random bytes, e.g. `openssl rand -hex 32`),
   `MCP_API_KEY` (>=32 random bytes), optional `SESSION_SECRET_KEY_PREVIOUS` during rotation only.
3. Update VPS compose to use file-based env (`_FILE`) and Compose secrets/bind mounts (see
   `docker-compose.example.yml`) and `APP_ENV=production`; remove all secret values from
   `environment:`. Keep a backup copy of the old compose locally if rollback is needed.
4. Deploy with `ENV_NAME=prod scripts/deploy.sh` (run from this repo on the operator workstation).
5. Verify:
   ```bash
   docker inspect antleads-test --format '{{.Config.Env}}' | grep -E 'SESSION_SECRET_KEY=|MCP_API_KEY=|INITIAL_PASSWORD='
   # expected: no matches (only *_FILE paths)
   docker exec antleads-test printenv | grep -E 'SESSION_SECRET_KEY=|MCP_API_KEY=|INITIAL_PASSWORD='
   # expected: no matches
   curl -fsS https://lead.uplay.com.br/health
   ```
6. Rotate/invalidate old credentials: revoke old MCP keys in **Configuration → MCP**, generate new
   keys for Claude/Gemini, update client headers, verify old tokens return 401; force admin password
   change (see below) and change `rayol` password from the temporary one.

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
