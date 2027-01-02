#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
SYNC_SCRIPT="${SYNC_SCRIPT:-${SCRIPT_DIR}/sync-protect-master-ruleset.sh}"
LIVE_RULESET=0

usage() {
  cat <<'EOF'
Usage: scripts/check-ci-gate-drift.sh [--root <repo-dir>] [--live-ruleset | --skip-live-ruleset]

Verify that .github/workflows/ci.yml, CONTRIBUTING.md, and
.github/pull_request_template.md stay aligned on "CI Gate" and strict status
check enforcement.

Options:
  --root <repo-dir>   Repository root to inspect (default: script parent dir)
  --live-ruleset      Also verify live GitHub ruleset 30408985 via
                      scripts/sync-protect-master-ruleset.sh --check.
                      Fails on confirmed drift; emits a GitHub Actions warning
                      annotation and exits 0 on HTTP 401/403 permission errors.
  --skip-live-ruleset Skip live GitHub ruleset API verification (default, offline-safe).
  -h, --help          Show this help message.
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --root)
      if [ "$#" -lt 2 ]; then
        echo "ERROR: --root requires a directory argument." >&2
        exit 2
      fi
      ROOT_DIR="$2"
      shift 2
      ;;
    --live-ruleset)
      LIVE_RULESET=1
      shift
      ;;
    --skip-live-ruleset)
      LIVE_RULESET=0
      shift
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
done

CI_WORKFLOW="${ROOT_DIR}/.github/workflows/ci.yml"
CONTRIBUTING_DOC="${ROOT_DIR}/CONTRIBUTING.md"
PR_TEMPLATE="${ROOT_DIR}/.github/pull_request_template.md"

FAILURES=0

check_file_exists() {
  local path="$1"
  if [ ! -f "$path" ]; then
    echo "ERROR: Required governance file missing: ${path}" >&2
    FAILURES=$((FAILURES + 1))
    return 1
  fi
  return 0
}

if check_file_exists "$CI_WORKFLOW"; then
  if ! grep -Eq '^[[:space:]]+name:[[:space:]]*CI Gate[[:space:]]*$' "$CI_WORKFLOW"; then
    echo "ERROR: ${CI_WORKFLOW} must define 'name: CI Gate'." >&2
    FAILURES=$((FAILURES + 1))
  fi
fi

if check_file_exists "$CONTRIBUTING_DOC"; then
  if ! grep -Fq 'CI Gate' "$CONTRIBUTING_DOC"; then
    echo "ERROR: ${CONTRIBUTING_DOC} must reference 'CI Gate'." >&2
    FAILURES=$((FAILURES + 1))
  fi
  if ! grep -Fq 'strict_required_status_checks_policy' "$CONTRIBUTING_DOC"; then
    echo "ERROR: ${CONTRIBUTING_DOC} must document 'strict_required_status_checks_policy'." >&2
    FAILURES=$((FAILURES + 1))
  fi
  if grep -Eq 'with `build-and-test` required|required `build-and-test` workflow' "$CONTRIBUTING_DOC"; then
    echo "ERROR: ${CONTRIBUTING_DOC} still instructs keeping 'build-and-test' as the required check instead of 'CI Gate'." >&2
    FAILURES=$((FAILURES + 1))
  fi
fi

if check_file_exists "$PR_TEMPLATE"; then
  if ! grep -Fq 'CI Gate' "$PR_TEMPLATE"; then
    echo "ERROR: ${PR_TEMPLATE} must reference 'CI Gate'." >&2
    FAILURES=$((FAILURES + 1))
  fi
fi

if [ "$LIVE_RULESET" -eq 1 ]; then
  if [ ! -x "$SYNC_SCRIPT" ]; then
    echo "ERROR: Live ruleset sync script is missing or not executable: ${SYNC_SCRIPT}" >&2
    FAILURES=$((FAILURES + 1))
  else
    LIVE_RC=0
    LIVE_OUTPUT="$("$SYNC_SCRIPT" --check 2>&1)" || LIVE_RC=$?
    if [ "$LIVE_RC" -eq 0 ]; then
      printf '%s\n' "$LIVE_OUTPUT"
    elif [ "$LIVE_RC" -eq 3 ]; then
      if [ -n "$LIVE_OUTPUT" ]; then
        printf '%s\n' "$LIVE_OUTPUT" >&2
      fi
      echo "::warning title=CI Gate live ruleset drift check skipped::Unable to read GitHub ruleset ${RULESET_ID:-30408985} on ${REPO:-Gaspar1992/Tradams} (HTTP 401/403). Fork pull request tokens and restricted tokens cannot query the rulesets API; run ./scripts/sync-protect-master-ruleset.sh --check with maintainer credentials."
    else
      if [ -n "$LIVE_OUTPUT" ]; then
        printf '%s\n' "$LIVE_OUTPUT" >&2
      fi
      if printf '%s\n' "$LIVE_OUTPUT" | grep -Fq 'DRIFT DETECTED:'; then
        echo "::error title=CI Gate live ruleset drift detected::Live ruleset ${RULESET_ID:-30408985} on ${REPO:-Gaspar1992/Tradams} does not match expected CI Gate strict status checks policy. Run ./scripts/sync-protect-master-ruleset.sh --apply with maintainer credentials."
      else
        echo "::error title=CI Gate live ruleset drift check failed::Failed to verify live ruleset ${RULESET_ID:-30408985} on ${REPO:-Gaspar1992/Tradams} (exit ${LIVE_RC})."
      fi
      FAILURES=$((FAILURES + 1))
    fi
  fi
fi

if [ "$FAILURES" -gt 0 ]; then
  echo "CI Gate governance drift check failed with ${FAILURES} issue(s)." >&2
  exit 1
fi

echo "OK: .github/workflows/ci.yml, CONTRIBUTING.md, and .github/pull_request_template.md are aligned on CI Gate."
