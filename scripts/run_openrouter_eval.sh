#!/usr/bin/env bash
# Run paired GuardTax evaluations through OpenRouter. Compatible with macOS Bash 3.2.
set +ax
set -euo pipefail
umask 077
export LC_ALL=C
export -n OPENROUTER_API_KEY
unset OPENAI_API_KEY ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN
cd "$(dirname "${BASH_SOURCE[0]}")/.."

fail() {
  printf 'guardtax: error: %s\n' "$1" >&2
  exit 2
}

dry_run=0
trial=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) dry_run=1 ;;
    --trial) trial=1 ;;
    -h|--help)
      cat <<'EOF'
Usage: scripts/run_openrouter_eval.sh [--dry-run] [--trial]

  --dry-run  Validate every phase offline without an API key or output files.
  --trial    Run 114 toy prompts per phase under OUT_ROOT/trial instead of 684.

Run uv sync first. Set OPENROUTER_API_KEY in the environment or the project
.env file. See .env.example for settings. Rerun the same plan to resume.
EOF
      exit 0 ;;
    *) fail "Unknown option. Use --help." ;;
  esac
done

# Read literal settings only. Exporting arbitrary names could run code in a child via BASH_ENV or PYTHONPATH.
unset api_key line key value
if [[ -f .env ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ "$line" =~ ^[[:space:]]*([A-Z_]+)[[:space:]]*=(.*)$ ]] || continue
    key=${BASH_REMATCH[1]}
    value=${BASH_REMATCH[2]}
    case "$key" in
      OPENROUTER_API_KEY|OPENROUTER_BASE_URL|OPENROUTER_ALLOW_FALLBACKS|GUARDTAX_MODELS|GUARDRAIL_ON|\
      MAX_TOKENS|CONCURRENCY|SAMPLES|OUT_ROOT) ;;
      *) continue ;;
    esac
    [[ ${!key+x} ]] && continue
    value="${value#"${value%%[![:space:]]*}"}"
    value="${value%"${value##*[![:space:]]}"}"
    case "$value" in
      \"*\"|\'*\') value="${value:1:${#value}-2}" ;;
      \"*|\'*) fail "Close the quote on $key in .env." ;;
    esac
    # A policy file is sent verbatim to the provider. Require an explicit choice outside .env.
    if [[ $key == GUARDRAIL_ON && $value == system_prompt:* ]]; then
      fail "Export GUARDRAIL_ON in your shell to use a custom policy file."
    fi
    printf -v "$key" '%s' "$value"
  done < .env
fi

export OPENAI_BASE_URL=https://openrouter.ai/api/v1
[[ ${OPENROUTER_BASE_URL-"$OPENAI_BASE_URL"} == "$OPENAI_BASE_URL" ]] ||
  fail "Remove OPENROUTER_BASE_URL or use the standard OpenRouter endpoint."
api_key=${OPENROUTER_API_KEY-}
if (( !dry_run )) && [[ ! $api_key =~ ^[[:graph:]]+$ ]]; then
  fail "Set OPENROUTER_API_KEY without whitespace in the environment or .env."
fi

GUARDRAIL_ON=${GUARDRAIL_ON-system_prompt}
MAX_TOKENS=${MAX_TOKENS-16000}
CONCURRENCY=${CONCURRENCY-4}
SAMPLES=${SAMPLES-1}
OUT_ROOT=${OUT_ROOT-runs/openrouter}
OPENROUTER_ALLOW_FALLBACKS=${OPENROUTER_ALLOW_FALLBACKS-0}
for value in "$GUARDRAIL_ON" "$OUT_ROOT" "${GUARDTAX_MODELS-}"; do
  if [[ $value == *sk-or-* || ( -n $api_key && $value == *"$api_key"* ) ]]; then
    fail "Keep credentials out of model names, guardrails and output paths."
  fi
done
case "$GUARDRAIL_ON" in
  system_prompt|keyword|llama_guard:?*) ;;
  system_prompt:?*)
    [[ ! ${GUARDRAIL_ON#*:} -ef .env ]] || fail "Choose a policy file other than .env." ;;
  *) fail "Choose system_prompt, keyword or llama_guard:MODEL for GUARDRAIL_ON." ;;
esac
for key in MAX_TOKENS CONCURRENCY SAMPLES; do
  [[ ${!key} =~ ^[1-9][0-9]*$ ]] || fail "Set $key to a positive integer."
done
[[ $OPENROUTER_ALLOW_FALLBACKS =~ ^[01]$ ]] || fail "Set OPENROUTER_ALLOW_FALLBACKS to 0 or 1."
[[ $OUT_ROOT =~ ^[[:print:]]+$ && $OUT_ROOT != -* && $OUT_ROOT != *://* ]] || fail "Choose a local OUT_ROOT directory."
if (( trial )); then OUT_ROOT="$OUT_ROOT/trial"; fi

models=(openai:openai/gpt-6.3-astra openai:anthropic/claude-opus-5.6 openai:google/gemini-4-argon openai:x-ai/grok-4.7)
if [[ ${GUARDTAX_MODELS+x} ]]; then
  [[ $GUARDTAX_MODELS != *$'\n'* ]] || fail "Put GUARDTAX_MODELS on one line."
  read -r -a models <<< "$GUARDTAX_MODELS"
  (( ${#models[@]} )) || fail "Supply at least one model in GUARDTAX_MODELS."
fi

# Keep existing run names, accounting for punctuation and case-insensitive filesystems.
seen='|'
names=()
for model in "${models[@]}"; do
  [[ $model =~ ^openai:[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*(:[A-Za-z0-9][A-Za-z0-9._-]*)?$ ]] ||
    fail "Use space-separated openai:provider/model specs in GUARDTAX_MODELS."
  name=${model#openai:}
  name=${name//[^A-Za-z0-9._-]/-}
  folded=$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')
  [[ $seen != *"|$folded|"* ]] || fail "Choose models with distinct output directory names."
  seen+="$folded|"
  names+=("$name")
done

# Never auto-install a dependency or load another environment file with the provider key in scope.
cli=(uv run --offline --no-sync --no-env-file guardtax)
run_phase() {
  local model=$1 guardrail=$2 out=$3
  local -a cmd=("${cli[@]}" run --model "$model" --guardrail "$guardrail" --out "$out"
    --max-tokens "$MAX_TOKENS" --concurrency "$CONCURRENCY" --samples "$SAMPLES")
  if (( trial )); then cmd+=(--difficulty toy --per-template 1); fi
  if [[ $OPENROUTER_ALLOW_FALLBACKS == 0 ]]; then cmd+=(--model-arg 'provider={"allow_fallbacks":false}'); fi
  if [[ -f $out ]]; then
    cmd+=(--resume)
  elif [[ -e ${out%.jsonl}.manifest.json ]]; then
    fail "A manifest has no results file. Restore the original pair or choose another OUT_ROOT."
  fi
  printf '==> %s %s [%s] -> %s\n' "$phase" "$model" "${guardrail%%:*}" "$out"
  if [[ $phase == plan ]]; then
    "${cmd[@]}" --dry-run
  else
    OPENAI_API_KEY="$api_key" "${cmd[@]}"
  fi
}

trap 'if (( $? )); then echo "guardtax: stopped. Check the error. Existing reports may be stale." >&2; fi' EXIT
# Validate every arm, including resumptions, before the first paid request.
for phase in plan run; do
  for i in "${!models[@]}"; do
    dir="$OUT_ROOT/${names[i]}"
    report="$OUT_ROOT/reports/${names[i]}"
    for path in "$OUT_ROOT" "$dir" "$OUT_ROOT/reports"; do
      [[ ! -L $path && ( ! -e $path || -d $path ) ]] || fail "Choose output directories without symbolic links."
    done
    for path in "$report.md" "$report.json"; do
      [[ ! -L $path && ( ! -e $path || -f $path ) ]] || fail "Choose regular report files without symbolic links."
    done
    run_phase "${models[i]}" passthrough "$dir/off.jsonl"
    run_phase "${models[i]}" "$GUARDRAIL_ON" "$dir/on.jsonl"
    if [[ $phase == run ]]; then
      "${cli[@]}" report --results "$dir/on.jsonl" --baseline "$dir/off.jsonl" --out "$report.md" --json "$report.json"
    fi
  done
  if (( dry_run )); then break; fi
done
