#!/usr/bin/env bash
# Runs ON the VPS (invoked by .github/workflows/cd.yml over SSH).
# Demo shape only: single api container, DEMO_MODE=1, synthetic data, no LLM keys.
set -euo pipefail
cd /opt/enterprise-rag-suite
PORT=3400
SITE=rag.187-4-213-4.sslip.io
CONTAINER=enterprise-rag-suite-api

# --- Port guard: free, or already ours; never kill anything. ---
if ss -tln 2>/dev/null | grep -qE "[:.]${PORT}[[:space:]]"; then
  if docker ps --filter "name=^/${CONTAINER}$" --format '{{.Ports}}' | grep -q "127.0.0.1:${PORT}->"; then
    echo "port ${PORT} already held by ${CONTAINER}; continuing (redeploy)"
  else
    echo "ERROR: port ${PORT} is occupied by something else; refusing to touch it." >&2
    ss -tlnp 2>/dev/null | grep -E "[:.]${PORT}[[:space:]]" >&2 || true
    exit 1
  fi
fi

# --- Server .env: generate once, never print values. ---
if [ ! -f .env ]; then
  umask 077
  {
    printf 'API_KEY=%s\n' "$(openssl rand -hex 32)"
    printf 'JWT_SECRET=%s\n' "$(openssl rand -hex 32)"
    printf 'DEMO_MODE=1\n'
  } > .env
  echo "generated server .env (values not printed)"
fi
chmod 600 .env

# --- Build + start (resource-limited; see docker-compose.demo.yml). ---
docker compose -f docker-compose.demo.yml up -d --build

# --- Health gate with retries (loaded VPS: be patient). ---
ok=0
for i in $(seq 1 36); do
  if curl -sf --max-time 5 "http://127.0.0.1:${PORT}/health" >/dev/null; then ok=1; break; fi
  sleep 5
done
if [ "$ok" != 1 ]; then
  echo "ERROR: health check failed after retries; container logs:" >&2
  docker logs --tail 100 "$CONTAINER" >&2 || true
  exit 1
fi
echo "health OK: http://127.0.0.1:${PORT}/health"

# --- Caddy site: idempotent, backed up, validated, rollback on failure. ---
caddy_status="skipped"
if command -v caddy >/dev/null && [ -f /etc/caddy/Caddyfile ]; then
  if grep -rqs "$SITE" /etc/caddy/Caddyfile /etc/caddy/sites-enabled /etc/caddy/conf.d 2>/dev/null; then
    caddy_status="already-present"
  else
    ts="$(date +%Y%m%d%H%M%S)"
    backup="/etc/caddy/Caddyfile.bak-rag-${ts}"
    cp -a /etc/caddy/Caddyfile "$backup"
    added_file=""
    if grep -qE '^[[:space:]]*import[[:space:]]+sites-enabled/\*' /etc/caddy/Caddyfile; then
      mkdir -p /etc/caddy/sites-enabled
      added_file=/etc/caddy/sites-enabled/enterprise-rag-suite.caddy
      cp deploy/Caddyfile "$added_file"
    elif grep -qE '^[[:space:]]*import[[:space:]]+conf\.d/\*' /etc/caddy/Caddyfile; then
      mkdir -p /etc/caddy/conf.d
      added_file=/etc/caddy/conf.d/enterprise-rag-suite.caddy
      cp deploy/Caddyfile "$added_file"
    else
      printf '\n' >> /etc/caddy/Caddyfile
      cat deploy/Caddyfile >> /etc/caddy/Caddyfile
    fi
    rollback() {
      cp -a "$backup" /etc/caddy/Caddyfile
      [ -n "$added_file" ] && rm -f "$added_file"
      systemctl reload caddy 2>/dev/null || caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile 2>/dev/null || true
    }
    if ! caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile; then
      echo "ERROR: caddy validate failed; restoring backup ${backup}" >&2
      rollback; exit 1
    fi
    if ! { systemctl reload caddy 2>/dev/null || caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile; }; then
      echo "ERROR: caddy reload failed; restoring backup ${backup}" >&2
      rollback; exit 1
    fi
    caddy_status="installed (backup: ${backup})"
  fi
else
  echo "WARNING: Caddy layout not recognized (/etc/caddy/Caddyfile missing); API is up on localhost only. Manual Caddy step needed: add deploy/Caddyfile site ${SITE} -> 127.0.0.1:${PORT}" >&2
fi
echo "caddy: ${caddy_status}"

# --- Public verification (cert issuance can lag; warn, don't fail the deploy). ---
if [ "$caddy_status" != "skipped" ]; then
  pub=0
  for i in $(seq 1 18); do
    if curl -sf --max-time 10 "https://${SITE}/health" >/dev/null; then pub=1; break; fi
    sleep 5
  done
  [ "$pub" = 1 ] && echo "public health OK: https://${SITE}/health" \
    || echo "WARNING: https://${SITE}/health not answering yet (TLS issuance may still be in progress)" >&2
fi

echo "DEPLOYED demo: https://${SITE}/  (local: http://127.0.0.1:${PORT}/, docs: https://${SITE}/docs)"
