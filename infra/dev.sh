#!/usr/bin/env bash
# One command for the whole local stack (solo mode), safe to re-run:
#
#   infra/dev.sh up       # docker + stack + emulator + lab agent + grader
#   infra/dev.sh status   # what is running
#   infra/dev.sh down     # stop the host agents (and the stack with --all)
#   infra/dev.sh logs     # follow the host agents' logs
#
# The lab agent and the grader run in the background with their pid and log
# in .run/, so they keep running after the terminal that started them closes.
# An existing AVD is booted as is; it is only created (make avd-up) when
# missing, since creating one wipes it.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="$ROOT/.run"
AVD_NAME="${AVD_NAME:-masdojo_avd}"
SERIAL="${EMULATOR_SERIAL:-emulator-5554}"
mkdir -p "$RUN"
cd "$ROOT"

say() { printf '\033[36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[33m!!\033[0m %s\n' "$*"; }

sdk_root() {
  for d in "${ANDROID_SDK_ROOT:-}" "${ANDROID_HOME:-}" "$HOME/Library/Android/sdk" \
           /opt/homebrew/share/android-commandlinetools /usr/local/share/android-commandlinetools "$HOME/Android/Sdk"; do
    [ -n "$d" ] && [ -x "$d/emulator/emulator" ] && { echo "$d"; return; }
  done
}

alive() { [ -f "$RUN/$1.pid" ] && kill -0 "$(cat "$RUN/$1.pid")" 2>/dev/null; }

start_bg() { # name, make target
  if alive "$1"; then say "$1 already running (pid $(cat "$RUN/$1.pid"))"; return; fi
  say "starting $1 (log: .run/$1.log)"
  nohup make --no-print-directory "$2" >"$RUN/$1.log" 2>&1 &
  echo $! >"$RUN/$1.pid"
}

stop_bg() { # name, process pattern
  if alive "$1"; then say "stopping $1"; fi
  # make -> sh -> python: stop the real process by what it runs, not just make
  pkill -f "$2" 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -f "$2" >/dev/null || break; sleep 0.5; done
  pkill -9 -f "$2" 2>/dev/null || true # a grader blocked on its queue ignores TERM
  [ -f "$RUN/$1.pid" ] && kill "$(cat "$RUN/$1.pid")" 2>/dev/null || true
  rm -f "$RUN/$1.pid"
}

device_up() { adb -s "$SERIAL" get-state 2>/dev/null | grep -q device; }

up() {
  # 1. docker
  if ! docker info >/dev/null 2>&1; then
    if command -v colima >/dev/null; then say "starting colima"; colima start; else warn "start Docker first"; exit 1; fi
  fi

  # 2. the host python for the agents
  if [ ! -x runner/.venv/bin/python ]; then
    py="$(command -v python3.11 || command -v python3.12 || command -v python3)"
    say "creating runner/.venv with $py"
    "$py" -m venv runner/.venv
    runner/.venv/bin/pip install -q -e "runner[lab,device]"
  fi

  # 3. the stack
  say "starting the stack (solo)"
  make --no-print-directory solo >"$RUN/stack.log" 2>&1 || { tail -20 "$RUN/stack.log"; exit 1; }

  # 4. the device
  if device_up; then
    say "$SERIAL is up"
  else
    sdk="$(sdk_root)"
    [ -n "$sdk" ] || { warn "no Android SDK found; set ANDROID_SDK_ROOT"; exit 1; }
    if "$sdk/emulator/emulator" -list-avds | grep -qx "$AVD_NAME"; then
      say "booting $AVD_NAME"
      nohup "$sdk/emulator/emulator" -avd "$AVD_NAME" -no-window -no-audio -no-boot-anim \
        -writable-system -no-snapshot -gpu swiftshader_indirect >"$RUN/emulator.log" 2>&1 &
      echo $! >"$RUN/emulator.pid"
    else
      say "no $AVD_NAME yet: creating it (make avd-up)"
      ANDROID_SDK_ROOT="$sdk" make --no-print-directory avd-up
    fi
    adb -s "$SERIAL" wait-for-device
    until [ "$(adb -s "$SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = "1" ]; do sleep 2; done
  fi
  adb -s "$SERIAL" root >/dev/null 2>&1 || true
  sleep 2
  adb -s "$SERIAL" wait-for-device
  if ! adb -s "$SERIAL" shell pidof frida-server >/dev/null 2>&1; then
    adb -s "$SERIAL" shell "nohup /data/local/tmp/frida-server >/dev/null 2>&1 &" || true
  fi

  # 5. the host agents
  start_bg lab-agent lab-host
  start_bg grader runner-host

  sleep 3
  status
  say "open http://localhost:5173"
}

status() {
  printf '%-10s %s\n' docker "$(docker info >/dev/null 2>&1 && echo up || echo down)"
  printf '%-10s %s\n' stack "$(curl -s -o /dev/null -w '%{http_code}' localhost:8000/config | sed 's/200/up/;s/000/down/')"
  printf '%-10s %s\n' device "$(device_up && echo "$SERIAL up" || echo down)"
  for a in lab-agent grader; do
    printf '%-10s %s\n' "$a" "$(alive "$a" && echo "running (pid $(cat "$RUN/$a.pid"))" || echo stopped)"
  done
}

down() {
  stop_bg lab-agent "[-]m runner.lab.agent"
  stop_bg grader "[-]m runner.worker"
  # the agent's mitmdump child outlives it and would hold the proxy port
  pkill -f "mitmdump.*proxy_addon.py" 2>/dev/null || true
  if [ "${1:-}" = "--all" ]; then
    say "stopping the stack"
    docker compose --profile lab down
    if alive emulator; then say "stopping the emulator"; adb -s "$SERIAL" emu kill || true; rm -f "$RUN/emulator.pid"; fi
  fi
}

case "${1:-up}" in
  up) up ;;
  status) status ;;
  down) down "${2:-}" ;;
  logs) tail -f "$RUN"/lab-agent.log "$RUN"/grader.log ;;
  *) echo "usage: $0 up|status|down [--all]|logs"; exit 2 ;;
esac
