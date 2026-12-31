#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

usage() {
  cat <<'EOF'
Usage: scripts/check-ci-gate-drift.sh [--root <repo-dir>]

Verify that .github/workflows/ci.yml, CONTRIBUTING.md, and
.github/pull_request_template.md stay aligned on "CI Gate" and strict status
check enforcement.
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

if [ "$FAILURES" -gt 0 ]; then
  echo "CI Gate governance drift check failed with ${FAILURES} issue(s)." >&2
  exit 1
fi

echo "OK: .github/workflows/ci.yml, CONTRIBUTING.md, and .github/pull_request_template.md are aligned on CI Gate."
