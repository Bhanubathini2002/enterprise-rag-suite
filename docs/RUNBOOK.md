# Runbook

## Deploy (live demo — Hugging Face Spaces)
Push to the Space repo; HF builds the Dockerfile (`DEMO_MODE=1`, port 7860).
Verify: `curl https://<space-host>/health`, one ask per project, `/eval`.

## Deploy (production VPS — ready, one manual step)
Artifacts: `docker-compose.prod.yml`, `deploy/Caddyfile`, `.github/workflows/cd.yml`.
**Manual step (not yet done):** install the CD deploy public key in the VPS
`~/.ssh/authorized_keys` and set repo secrets `VPS_HOST`, `VPS_USER`,
`VPS_SSH_KEY`, `API_KEY`, `POSTGRES_PASSWORD`. Until then CD is inert and no
VPS deployment has happened — the live demo is the HF Space.
Then: merge to `main` → CD builds, rsyncs, `docker compose -f docker-compose.prod.yml up -d`,
health-checks `/health`.

## Rollback
HF Space: revert the Space commit. VPS: `docker compose -f docker-compose.prod.yml up -d`
with the previous image tag (`IMAGE_TAG=<prev>`); DB migrations are additive-only.

## Incidents
- Abstention spike: check `/eval`, grader distribution in traces, corpus freshness.
- ACL complaint: reproduce with tenant/department headers; leakage = sev-1, disable project route.
- Provider outage: local extractive path keeps cited answers; alert on provider error rate.
- Rate-limit storm: raise per-tenant limits in config, check `rate_limited_total`.
