#!/usr/bin/env bash
# Live field-verification: submit the three reference tasks to a running MASDojo
# and assert the real emulator grades each correct answer PASS and a wrong answer
# FAIL. Intended to run on a KVM host with the full stack up (see
# .github/workflows/kvm-live-grade.yml). Exits non-zero on any mismatch.
set -euo pipefail

API="${API:-http://localhost:8000}"
EMAIL="ci+$(date +%s)@masdojo.test"
PASS="password123"

jq_get() { python3 -c "import sys,json;print(json.load(sys.stdin)$1)"; }

echo "==> register + login"
curl -fsS -X POST "$API/auth/register" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"display_name\":\"CI\",\"password\":\"$PASS\"}" >/dev/null
TOK="$(curl -fsS -X POST "$API/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASS\"}" | jq_get "['access_token']")"

FRIDA_BYPASS='Java.perform(function(){Java.use("org.masdojo.vaultguard.RootChecker").isDeviceRooted.implementation=function(){return false;};});'

# task_id | payload json | expected status
submit_and_wait() {
  local task="$1" payload="$2" want="$3"
  local sid status
  sid="$(curl -fsS -X POST "$API/submissions/$task" -H "Authorization: Bearer $TOK" \
    -H 'Content-Type: application/json' -d "{\"payload\":$payload}" | jq_get "['id']")"
  for _ in $(seq 1 80); do
    # Tolerate a transient blip in the poll; only a terminal status is authoritative.
    status="$(curl -fsS "$API/submissions/$sid" -H "Authorization: Bearer $TOK" 2>/dev/null \
      | jq_get "['status']" 2>/dev/null)" || { sleep 3; continue; }
    case "$status" in passed|failed|error) break;; esac
    sleep 3
  done
  if [[ "$status" != "$want" ]]; then
    echo "!! $task: expected $want, got $status (submission $sid)" >&2
    curl -fsS "$API/submissions/$sid" -H "Authorization: Bearer $TOK" >&2
    return 1
  fi
  echo "   ok: $task -> $status"
}

# 001 and 005 are seeded per learner: derive THIS learner's answer the way the
# runner does (user id + INSTALL_SALT from .env), and prove the old public
# answers no longer pass.
USER_ID="$(curl -fsS "$API/auth/me" -H "Authorization: Bearer $TOK" | jq_get "['id']")"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export INSTALL_SALT="${INSTALL_SALT:-$(grep -E '^INSTALL_SALT=' "$REPO/.env" | cut -d= -f2-)}"
answer_for() {
  python3 - "$REPO" "$USER_ID" "$1" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, f"{sys.argv[1]}/runner")
from runner.seeds import derive_seed, generate_challenge
task = sys.argv[3]
print(generate_challenge(Path(sys.argv[1]) / "tasks" / task, derive_seed(int(sys.argv[2]), task))["answer"])
PY
}

echo "==> 001 static_assert, seeded (own PASS, public key FAIL)"
submit_and_wait "001-find-hardcoded-secret" "{\"value\":\"$(answer_for 001-find-hardcoded-secret)\"}" passed
submit_and_wait "001-find-hardcoded-secret" '{"value":"msd_live_sk_8f3c1d77a94b42e0b6c5e9f0a1d2c3b4"}' failed

echo "==> 005 network_assert, seeded (own PASS, old public token FAIL)"
submit_and_wait "005-intercept-api-call" "{\"value\":\"$(answer_for 005-intercept-api-call)\"}" passed
submit_and_wait "005-intercept-api-call" '{"value":"FLAG{n3tw0rk_1nt3rc3pt3d}"}' failed

echo "==> 009 frida_assert (PASS then FAIL)"
submit_and_wait "009-root-detection-bypass" "{\"script\":$(python3 -c "import json,sys;print(json.dumps('$FRIDA_BYPASS'))")}" passed
submit_and_wait "009-root-detection-bypass" '{"script":"Java.perform(function(){});"}' failed

echo "==> all live PASS/FAIL assertions held"
