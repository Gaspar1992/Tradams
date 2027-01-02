#!/usr/bin/env bash
set -euo pipefail

REPO="${REPO:-Gaspar1992/Tradams}"
RULESET_ID="${RULESET_ID:-30408985}"
REQUIRED_CONTEXT="${REQUIRED_CONTEXT:-CI Gate}"
GH_BIN="${GH_BIN:-gh}"

usage() {
  cat <<'EOF'
Usage: scripts/sync-protect-master-ruleset.sh (--check | --apply)

Inspect or idempotently align GitHub ruleset "Protect master" (30408985) on
Gaspar1992/Tradams so that required_status_checks enforces only "CI Gate" with
strict_required_status_checks_policy enabled, while preserving name, target,
enforcement, bypass_actors, conditions, and all non-status-check rules.

Options:
  --check   Read-only check; exits 0 if aligned, 1 if drifted/error, 3 if HTTP 401/403 permission denied.
  --apply   Idempotently update the ruleset via gh api PUT and print verified JSON.
  -h, --help
            Show this help message.

Environment overrides:
  REPO              Repository slug (default: Gaspar1992/Tradams)
  RULESET_ID        Ruleset numeric ID (default: 30408985)
  REQUIRED_CONTEXT  Required check context name (default: CI Gate)
  GH_BIN            GitHub CLI executable (default: gh)
EOF
}

MODE=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --check)
      if [ -n "$MODE" ]; then
        echo "ERROR: Specify only one of --check or --apply." >&2
        usage >&2
        exit 2
      fi
      MODE="check"
      ;;
    --apply)
      if [ -n "$MODE" ]; then
        echo "ERROR: Specify only one of --check or --apply." >&2
        usage >&2
        exit 2
      fi
      MODE="apply"
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

if [ -z "$MODE" ]; then
  echo "ERROR: Missing required mode (--check or --apply)." >&2
  usage >&2
  exit 2
fi

if ! command -v "$GH_BIN" >/dev/null 2>&1; then
  echo "ERROR: GitHub CLI '$GH_BIN' not found in PATH." >&2
  exit 1
fi

if ! command -v jq >/dev/null 2>&1; then
  echo "ERROR: 'jq' not found in PATH." >&2
  exit 1
fi

ENDPOINT="repos/${REPO}/rulesets/${RULESET_ID}"
API_ERR_FILE="$(mktemp)"
trap 'rm -f "$API_ERR_FILE"' EXIT

API_RC=0
RULESET_JSON="$("$GH_BIN" api "$ENDPOINT" 2>"$API_ERR_FILE")" || API_RC=$?
if [ "$API_RC" -ne 0 ]; then
  API_ERR="$(cat "$API_ERR_FILE")"
  if [ -n "$API_ERR" ]; then
    printf '%s\n' "$API_ERR" >&2
  fi
  if [ "$API_RC" -eq 4 ] || printf '%s\n%s\n' "$API_ERR" "$RULESET_JSON" | grep -Eiq '(HTTP[[:space:]]+40[13]|"status"[[:space:]]*:[[:space:]]*"?40[13]"?|401[[:space:]]+Unauthorized|403[[:space:]]+Forbidden|Resource not accessible by integration|Must have admin rights|Requires authentication|Bad credentials|gh auth login|GH_TOKEN)'; then
    echo "PERMISSION DENIED: Unable to read ruleset ${RULESET_ID} on ${REPO} (HTTP 401/403 or missing auth)." >&2
    exit 3
  fi
  echo "ERROR: Failed to query GitHub API endpoint '${ENDPOINT}' (exit ${API_RC})." >&2
  exit 1
fi

is_aligned() {
  local json="$1"
  printf '%s\n' "$json" | jq -e --arg ctx "$REQUIRED_CONTEXT" '
    ([.rules[]? | select(.type == "required_status_checks")] | length) == 1
    and (
      .rules[]
      | select(.type == "required_status_checks")
      | (.parameters.strict_required_status_checks_policy == true)
        and (([.parameters.required_status_checks[]? | .context]) == [$ctx])
    )
  ' >/dev/null
}

print_status_check_params() {
  local json="$1"
  printf '%s\n' "$json" | jq '.rules[]? | select(.type == "required_status_checks") | .parameters'
}

if [ "$MODE" = "check" ]; then
  if is_aligned "$RULESET_JSON"; then
    echo "OK: Ruleset ${RULESET_ID} on ${REPO} is aligned with '${REQUIRED_CONTEXT}' and strict_required_status_checks_policy=true."
    print_status_check_params "$RULESET_JSON"
    exit 0
  fi

  echo "DRIFT DETECTED: Ruleset ${RULESET_ID} on ${REPO} does not match expected required_status_checks policy." >&2
  echo "Expected:" >&2
  jq -n --arg ctx "$REQUIRED_CONTEXT" '{
    strict_required_status_checks_policy: true,
    required_status_checks: [{context: $ctx}]
  }' >&2
  echo "Actual:" >&2
  ACTUAL_PARAMS="$(print_status_check_params "$RULESET_JSON")"
  if [ -n "$ACTUAL_PARAMS" ]; then
    printf '%s\n' "$ACTUAL_PARAMS" >&2
  else
    echo "(missing required_status_checks rule)" >&2
  fi
  exit 1
fi

# --apply mode
if is_aligned "$RULESET_JSON"; then
  echo "OK: Ruleset ${RULESET_ID} on ${REPO} is already aligned; no update needed."
  print_status_check_params "$RULESET_JSON"
  exit 0
fi

PAYLOAD_JSON="$(
  printf '%s\n' "$RULESET_JSON" | jq --arg ctx "$REQUIRED_CONTEXT" '
    {
      name,
      target,
      enforcement,
      bypass_actors,
      conditions,
      rules: (
        if ([.rules[]? | select(.type == "required_status_checks")] | length) > 0 then
          (.rules | map(
            if .type == "required_status_checks" then
              .parameters = ((.parameters // {}) + {
                strict_required_status_checks_policy: true,
                required_status_checks: [{context: $ctx}]
              })
            else
              .
            end
          ))
        else
          ((.rules // []) + [{
            type: "required_status_checks",
            parameters: {
              strict_required_status_checks_policy: true,
              required_status_checks: [{context: $ctx}]
            }
          }])
        end
      )
    }
  '
)"

UPDATED_JSON="$(printf '%s\n' "$PAYLOAD_JSON" | "$GH_BIN" api -X PUT "$ENDPOINT" --input -)"

if ! is_aligned "$UPDATED_JSON"; then
  echo "ERROR: Ruleset ${RULESET_ID} response after PUT did not match expected policy." >&2
  print_status_check_params "$UPDATED_JSON" >&2
  exit 1
fi

echo "UPDATED: Ruleset ${RULESET_ID} on ${REPO} now enforces '${REQUIRED_CONTEXT}' with strict_required_status_checks_policy=true."
print_status_check_params "$UPDATED_JSON"
