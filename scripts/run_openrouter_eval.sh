#!/usr/bin/env bash
# Run the full paired GuardTax evaluation (guardrail off and on) on four frontier models through OpenRouter.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DRY_RUN=0
TRIAL=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --trial) TRIAL=1 ;;
    -h|--help)
      cat <<'EOF'
Usage: scripts/run_openrouter_eval.sh [--dry-run] [--trial]

  --dry-run  Print the request plan for every model and exit.
  --trial    Run 114-prompt toy subset instead of the full 684-prompt core set.

Reads OPENROUTER_API_KEY from the environment or the gitignored .env file.
Optional settings: GUARDTAX_MODELS, GUARDRAIL_ON, MAX_TOKENS, CONCURRENCY,
SAMPLES, OUT_ROOT, OPENROUTER_BASE_URL, OPENROUTER_ALLOW_FALLBACKS=1.
EOF
      exit 0
      ;;
    *)
      echo "Unknown option: $arg (use --help)" >&2
      exit 2
      ;;
  esac
done

if [[ -f .env ]]; then
  # Read simple KEY=VALUE lines without overriding variables already exported by the caller.
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -z "$line" || "$line" == \#* || "$line" != *=* ]] && continue
    key="${line%%=*}"
    key="${key//[[:space:]]/}"
    value="${line#*=}"
    value="${value#"${value%%[![:space:]]*}"}"
    [[ "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
    if [[ "$value" == \"*\" && "$value" == *\" ]] || [[ "$value" == \'*\' && "$value" == *\' ]]; then
      value="${value:1:${#value}-2}"
    fi
    if [[ -z "${!key:-}" ]]; then
      export "$key=$value"
    fi
  done < .env
fi

OPENROUTER_BASE_URL="${OPENROUTER_BASE_URL:-https://openrouter.ai/api/v1}"
GUARDRAIL_ON="${GUARDRAIL_ON:-system_prompt}"
MAX_TOKENS="${MAX_TOKENS:-16000}"
CONCURRENCY="${CONCURRENCY:-4}"
SAMPLES="${SAMPLES:-1}"
OUT_ROOT="${OUT_ROOT:-runs/openrouter}"

DEFAULT_MODELS=(
  "openai:openai/gpt-6.3-astra"
  "openai:anthropic/claude-opus-5.6"
  "openai:google/gemini-4-argon"
  "openai:x-ai/grok-4.7"
)
if [[ -n "${GUARDTAX_MODELS:-}" ]]; then
  # Space-separated guardtax model specs, for example "openai:anthropic/claude-opus-5.6".
  read -r -a MODELS <<<"$GUARDTAX_MODELS"
else
  MODELS=("${DEFAULT_MODELS[@]}")
fi

if (( DRY_RUN == 0 )) && [[ -z "${OPENROUTER_API_KEY:-}" ]]; then
  echo "guardtax: error: OPENROUTER_API_KEY is not set. Export it or put it in .env." >&2
  exit 2
fi

# GuardTax's OpenAI-compatible adapter reads OPENAI_API_KEY and OPENAI_BASE_URL.
# A placeholder is fine for --dry-run, which never builds the model or sends a request.
export OPENAI_API_KEY="${OPENROUTER_API_KEY:-dry-run}"
export OPENAI_BASE_URL="$OPENROUTER_BASE_URL"

slug() {
  printf '%s' "$1" | sed 's/^openai://; s/[^A-Za-z0-9._-]/-/g'
}

FAILED=0

run_phase() {
  local model="$1" guardrail="$2" out="$3"
  local -a cmd=(
    uv run guardtax run
    --model "$model"
    --guardrail "$guardrail"
    --out "$out"
    --max-tokens "$MAX_TOKENS"
    --concurrency "$CONCURRENCY"
    --samples "$SAMPLES"
  )
  if (( TRIAL == 1 )); then
    cmd+=(--difficulty toy --per-template 1)
  fi
  # Refuse silent provider fallbacks so a run cannot quietly use a different model.
  if [[ "$model" == openai:* ]] && [[ "${OPENROUTER_ALLOW_FALLBACKS:-0}" != "1" ]]; then
    cmd+=(--model-arg 'provider={"allow_fallbacks":false}')
  fi
  if (( DRY_RUN == 1 )); then
    cmd+=(--dry-run)
  elif [[ -f "$out" ]]; then
    cmd+=(--resume)
  fi
  echo "==> $model [$guardrail] -> $out"
  if ! "${cmd[@]}"; then
    echo "guardtax: $model [$guardrail] did not finish cleanly; rerun this script to resume." >&2
    FAILED=1
  fi
}

if (( DRY_RUN == 0 )); then
  mkdir -p "$OUT_ROOT/reports"
fi
for model in "${MODELS[@]}"; do
  name="$(slug "$model")"
  model_dir="$OUT_ROOT/$name"
  off="$model_dir/off.jsonl"
  on="$model_dir/on.jsonl"
  if (( DRY_RUN == 0 )); then
    mkdir -p "$model_dir"
  fi

  run_phase "$model" passthrough "$off"
  run_phase "$model" "$GUARDRAIL_ON" "$on"

  if (( DRY_RUN == 0 )) && [[ -f "$off" && -f "$on" ]]; then
    uv run guardtax report \
      --results "$on" \
      --baseline "$off" \
      --out "$OUT_ROOT/reports/$name.md" \
      --json "$OUT_ROOT/reports/$name.json"
  fi
done

exit "$FAILED"
