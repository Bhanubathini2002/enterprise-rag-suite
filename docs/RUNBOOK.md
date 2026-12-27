# Runbook

## Deploy (VPS live demo — LIVE since 2026-12-27)

Live at https://rag.187-4-213-4.sslip.io. First deploy: GitHub Actions run
52100045789 (success, 2m53s), verified from outside (health/landing/docs 200,
one cited ask per project, CRAG abstention, ingest/metrics 403 in demo mode,
existing chatbot/Grafana/Langfuse sites unaffected). Caddy site installed by
the deploy script (backup `/etc/caddy/Caddyfile.bak-rag-20261227111652`).
Repo secrets (names only): `VPS_SSH_KEY` (dedicated ed25519 private key,
exists only as a GitHub secret), `VPS_HOST`, `VPS_USER`. Repo variable
`VPS_DEPLOY_ENABLED=true`, so pushes to `main` touching the CD paths
auto-deploy; set it to `false` to stop CD (see Rollback).

**Deploy key install** (already done 2026-12-27; kept for rebuilds — run on the VPS as root, idempotent):

```bash
mkdir -p ~/.ssh && chmod 700 ~/.ssh && grep -qxF 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFIANyJj18EPW3lZrrbMRNcACdTAVy+lzb1LLSX4Y9z1 github-actions-deploy@enterprise-rag-suite' ~/.ssh/authorized_keys 2>/dev/null || echo 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFIANyJj18EPW3lZrrbMRNcACdTAVy+lzb1LLSX4Y9z1 github-actions-deploy@enterprise-rag-suite' >> ~/.ssh/authorized_keys; chmod 600 ~/.ssh/authorized_keys
```

Deploy public key fingerprint: `SHA256:EbhnYlpGLWA/Dsyiui/4cMdQsLVRcEkpnGqOZTfqg0o`.

**Enable + dispatch (already done; for rebuilds):**

```bash
gh variable set VPS_DEPLOY_ENABLED -R Bhanubathini2002/enterprise-rag-suite --body true
gh workflow run cd-vps -R Bhanubathini2002/enterprise-rag-suite
gh run watch -R Bhanubathini2002/enterprise-rag-suite
curl -sf https://rag.187-4-213-4.sslip.io/health
```

After that, pushes to `main` touching `src/**`, `frontend/**`, `configs/**`,
`Dockerfile`, `docker-compose.demo.yml`, `deploy/**`, or the CD workflow
auto-deploy.

**Fast pipeline (2026-12-27):** images are built in GitHub Actions with
layer cache and pushed to GHCR tagged by commit SHA
(`enterprise-rag-suite-api:<sha>`, `enterprise-rag-suite-frontend:<sha>`);
the VPS only pulls + restarts. The previous on-server build (Next.js on the
2-CPU VPS) exceeded 20 min and run 52102052890 was cancelled with the old
containers still serving. The short-lived `GITHUB_TOKEN` reaches the VPS on
stdin, is used for `docker login ghcr.io`, and is logged out after the pull.
Previous image tags are recorded in `.deploy-prev.env` before switching and
restored automatically if the health gate fails; `.deploy-current.env`
records what is live. Manual `deploy.sh` runs without `API_IMAGE` still
build on-server as a fallback.

### What CD does
1. SSH with the deploy key; VPS host key is **pinned** in the workflow
   (fingerprint `SHA256:Prcd9WAY2+g/2GQEE5Dq4HEqF2ImqD8r4iVYwKeJUhQ`,
   `StrictHostKeyChecking=yes` — no ssh-keyscan trust-on-first-use).
2. rsync `--delete` to `/opt/enterprise-rag-suite`, excluding
   `.git`/`.venv`/`.env` (server `.env` preserved).
3. `deploy/deploy.sh` on the server:
   - Port guard: 127.0.0.1:3400 must be free or already our container,
     else fail without touching anything.
   - Generates server `.env` once if absent (random `API_KEY`/`JWT_SECRET`,
     chmod 600, values never printed/committed).
   - Pulls the SHA-tagged GHCR images and
     `docker compose -f docker-compose.demo.yml up -d --no-build` — **demo
     shape**: api + CopilotKit frontend containers, `DEMO_MODE=1`,
     mem 512m / cpus 0.5 each, log rotation, tolerant healthchecks.
     (`docker-compose.prod.yml` is the full enterprise shape with
     Postgres+pgvector/Redis for real deployments; the app does not use
     them yet, so the shared VPS does not run them.)
   - Health gate: retries `http://127.0.0.1:3400/health`; on failure dumps
     container log tail and exits nonzero.
   - Caddy: installs `rag.187-4-213-4.sslip.io` → 127.0.0.1:3401 (frontend)
     idempotently (import-dir if the layout uses one, else appends the
     block), backs up `/etc/caddy/Caddyfile` first, `caddy validate`
     before reload, restores the backup and fails if validate/reload
     fails. Unrecognized layout → API stays on localhost and the script
     reports the manual Caddy step instead of guessing.
4. Verifies `https://rag.187-4-213-4.sslip.io/health` from the runner.

Verify after deploy: `/health`, landing `/`, `/docs`, one ask per project.

## Deploy (Hugging Face Spaces — alternative, blocked 2026-12-27)
HF returned `402 Payment Required` for new Docker Spaces on free cpu-basic
(PRO required). `scripts/deploy_hf.sh` deploys in one command if that changes.

## Rollback
- Demo: `gh variable set VPS_DEPLOY_ENABLED ... --body false` stops CD.
  On the VPS: `cd /opt/enterprise-rag-suite && docker compose -f docker-compose.demo.yml down`
  removes the demo; Caddy site removal = restore the `Caddyfile.bak-rag-*`
  backup (or delete the added import file), validate, reload.
- Code rollback: revert the commit on `main`; CD redeploys the previous code.
  Server `.env` is preserved across deploys and rollbacks.
- Prod shape: previous image tag (`IMAGE_TAG=<prev>`); DB migrations additive-only.

## Incidents
- Abstention spike: check `/eval`, grader distribution in traces, corpus freshness.
- ACL complaint: reproduce with tenant/department headers; leakage = sev-1, disable project route.
- Provider outage: local extractive path keeps cited answers; alert on provider error rate.
- Rate-limit storm: raise per-tenant limits in config, check `rate_limited_total`.
- Demo down: `docker logs --tail 100 enterprise-rag-suite-api` on the VPS;
  check port 3400 holder and Caddy status; existing sites must stay up —
  never restart Caddy with an unvalidated config.

## Chatbots + LLM generation (CopilotKit frontend, Grok proxy)

- Topology: Caddy -> frontend container `127.0.0.1:3401` (Next standalone +
  self-hosted CopilotKit runtime, 512m/0.5cpu) -> api container
  `127.0.0.1:3400` / compose-internal `api:8000`. Landing `/`, chatbots
  `/chat/{project_id}`, runtime `/api/copilotkit`, health `/health`
  (frontend + api). CopilotKit is MIT/open-source; no Copilot Cloud.
- LLM key: `deploy/deploy.sh` runs `deploy/llm_env.sh`, copying the Grok
  proxy key from `/root/EasyCLIProxyAPI/client.env` into
  `/opt/enterprise-rag-suite/.env` only if `LLM_API_KEY` is unset there.
  Value is never printed, logged, committed, or put in GitHub secrets.
  Defaults written if absent: `LLM_BASE_URL=https://grok.187-4-213-4.sslip.io/v1`,
  `LLM_MODEL=grok-4.7`. Change model: edit `LLM_MODEL` in server `.env`,
  then `docker compose -f docker-compose.demo.yml up -d api`.
  Disable generation: blank `LLM_API_KEY` in server `.env`, recreate api.
  No key found at deploy: warning in deploy log, app serves extractive
  cited answers (check `trace.generation` in an ask response).
- Abuse controls: `LLM_RATE_PER_MIN` (per real client IP via forwarded
  header, trusted only inside compose), `LLM_DAILY_CAP`,
  `LLM_QUERY_MAX_CHARS`, `LLM_MAX_TOKENS`, `LLM_TIMEOUT_S` — see README.
  Tune in server `.env`; recreate api to apply.
- Frontend down, api up: `docker logs enterprise-rag-suite-frontend`;
  Caddy upstream is 3401 (frontend). Rollback to api-only: point Caddy
  back to 3400 (backup in /etc/caddy/Caddyfile.bak-rag-*) and reload.

## Real-data serving (cache volume + fallback)

- Demo compose sets `REAL_DATA_SERVING=1`, `RAGSUITE_DATA_DIR=/data/datasets`
  on named volume `rag-datasets`. First boot fetches OPM pages, CUAD_v1.json
  (~40 MB, cached raw + normalized JSONL), MultiWOZ dialogues, PubMedQA rows
  in a background thread — `/health` answers immediately, projects flip
  `loading -> real` individually; check `GET /ready` `serving` detail.
  Subsequent boots load from cache after manifest SHA-256 verification
  (no network needed). Hash mismatch/unreadable cache -> refetch; fetch
  failure -> that project stays on synthetic seed (`state: fallback`,
  badge says so). Nothing here blocks or crashes the API.
- Disk: volume holds ~40 MB CUAD raw + a few MB JSONL. Inspect:
  `docker volume ls | grep rag-datasets`;
  `docker exec enterprise-rag-suite-api ls -la /data/datasets`.
- Force refresh: remove the volume (data re-fetches next boot; synthetic
  serves meanwhile): `docker compose -f docker-compose.demo.yml down &&
  docker volume rm enterprise-rag-suite_rag-datasets` (confirm exact name
  with `docker volume ls` first). Disable entirely: `REAL_DATA_SERVING=0`
  in server `.env`, recreate api — all projects synthetic.
- NC/GPL/NC-ND sources (FinanceBench, tickets, Elliptic, ChartQA, SciFact)
  have no serving fetcher. `REAL_DATA_LOCAL_ONLY=1` + a pre-fetched local
  cache enables them for local/research only — never set it on the public
  demo. PubMedQA badge/answers carry the research-only disclaimer.
