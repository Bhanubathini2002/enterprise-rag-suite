#!/usr/bin/env bash
# Copy the Grok-proxy API key server-to-server into this app's .env.
#
# Usage: llm_env.sh [SRC_ENV] [DEST_ENV]
#   SRC_ENV   existing proxy env on the VPS (default /root/EasyCLIProxyAPI/client.env)
#   DEST_ENV  this app's server .env       (default ./.env)
#
# Rules: never print/log the value; only fill LLM_API_KEY if dest has none;
# set LLM_BASE_URL/LLM_MODEL defaults only if absent; missing source/key is a
# warning (app stays in extractive mode), never a deploy failure.
set -uo pipefail

SRC="${1:-/root/EasyCLIProxyAPI/client.env}"
DEST="${2:-.env}"
DEFAULT_BASE_URL="https://grok.187-4-213-4.sslip.io/v1"
DEFAULT_MODEL="grok-4.7"

touch "$DEST"
chmod 600 "$DEST"

has_value() { # has_value VAR file -> true if VAR=nonempty present
  grep -qE "^$1=.+" "$2" 2>/dev/null
}

if has_value LLM_API_KEY "$DEST"; then
  echo "llm: LLM_API_KEY already set in ${DEST}; leaving it untouched"
else
  key=""
  if [ -r "$SRC" ]; then
    # First match among common names; strip export/quotes/CR. Value stays in
    # this variable only — never echoed.
    key="$(grep -m1 -E '^(export )?(LLM_API_KEY|OPENAI_API_KEY|GROK_API_KEY|XAI_API_KEY|API_KEY)=' "$SRC" \
      | sed -E 's/^export //; s/^[^=]+=//; s/^"//; s/"$//; s/^'"'"'//; s/'"'"'$//; s/\r$//' || true)"
  fi
  if [ -n "$key" ] && ! printf '%s' "$key" | grep -q '[[:space:]]'; then
    # Drop any empty LLM_API_KEY= line, then append. umask keeps 600.
    tmp="$(mktemp)"
    grep -vE '^LLM_API_KEY=$' "$DEST" > "$tmp" || true
    printf 'LLM_API_KEY=%s\n' "$key" >> "$tmp"
    cat "$tmp" > "$DEST"
    rm -f "$tmp"
    chmod 600 "$DEST"
    echo "llm: copied Grok proxy key from ${SRC} into ${DEST} (value not printed)"
  else
    echo "WARNING: llm: no usable API key found in ${SRC}; continuing in extractive mode (no LLM generation)" >&2
  fi
  unset key
fi

has_value LLM_BASE_URL "$DEST" || printf 'LLM_BASE_URL=%s\n' "$DEFAULT_BASE_URL" >> "$DEST"
has_value LLM_MODEL "$DEST" || printf 'LLM_MODEL=%s\n' "$DEFAULT_MODEL" >> "$DEST"
chmod 600 "$DEST"
exit 0
