# 005 - Intercept & Capture the API Call  ⭐ reference task

**Grader type:** `network_assert` (seeded per learner) · **MASVS:** MASVS-NETWORK-1

## The vulnerability
`apps/pulse` enrolls, receives a long-lived device token from its server, then
sends that token in a telemetry heartbeat over plain HTTP with no certificate
pinning. Anyone on-path (or running an intercepting proxy on a controlled
device) can read it.

## Per-learner target
Each learner gets an enrollment code (`enrollment.txt`). The server derives the
device token from the code and the install's secret `INSTALL_SALT`, so the token
is not in the APK or any file and differs per learner. The Pulse API is served
by the runner's bundled `backend/server.py` while grading, and by `vulnapi`
(published on host port 8090) for the learner's own lab.

## How the grader proves it
1. The runner starts the bundled mock backend and an mitmproxy recorder, sets the
   emulator's HTTP proxy to mitmproxy, and launches Pulse **enrolled as the
   learner** (`--es enroll <code>`).
2. Pulse POSTs `/api/v1/enroll`, then `device_token=...` to `/api/v1/telemetry`;
   mitmproxy records the flows.
3. `grader/grade.py` asserts the telemetry request was captured, that it carried
   this learner's token, and that the learner submitted the value on the wire.

## Rebuilding the target
```bash
infra/build-apps.sh pulse
# produces tasks/005-intercept-api-call/app/target.apk
```
`pulse_token()` in `backend/server.py`, `vulnapi/app.py` and
`challenge/generate.py` must agree (vulnapi/tests enforce it).
