# The in-browser lab

"Launch lab" on a task page opens a full-screen workspace:

| Column | What it is |
|--------|-----------|
| Mission | the task's briefing and numbered steps (`lab.yaml`), ticked off live, plus the submit box |
| Device | the emulator's screen, live, with mouse/keyboard input (Back / Home / Recents, Relaunch, Reset app data) |
| Tools | **Terminal** (lab workstation shell wired to the device), **Proxy** (HTTP history, Intercept, Repeater), **Files**, **Grader** |

## Running it

```bash
make dev           # all of it: stack, emulator, lab agent, grader (safe to re-run)
```

or piece by piece:

```bash
make solo          # backend, frontend, vulnapi + the `lab` workstation container
make avd-up        # create + root the AVD, start frida-server (recreates it)
make runner-host   # grader (terminal 1)
make lab-host      # lab agent: screen, input, proxy, device prep (terminal 2)
```

The lab agent (`runner/runner/lab/agent.py`) runs next to the emulator and talks to
the backend only through Redis. The screen comes from the emulator's own gRPC
controller (falls back to `adb screencap`). The proxy is mitmproxy on
`127.0.0.1:8082`; the device reaches it as `10.0.2.2:8082`.

HTTPS works like Burp with its certificate installed: the agent puts the
mitmproxy CA in the device's user CA store, and TLS to the scenario's hosts
(`.example`, `.test`, `.invalid`) is decrypted. An app that pins its
certificate completes the handshake and then drops the connection; that shows
in HTTP history as a `CONNECT` "Rejected by the app". TLS to any other host
passes through undecrypted and shows as a tunnel. VaultBank trusts user CAs for
its API host but pins it in code (`ApiConfig.pinnedVaultCall`, task 061).

On "Launch lab" the agent: attaches to the device, installs the task's target app,
checks frida-server, routes the device through the proxy, plants this learner's
data on the device, and launches the app. The backend writes the learner's task
files into the terminal workspace (`/work/<uid>/<task-id>`).

## Authoring: `tasks/<id>/lab.yaml`

```yaml
briefing: >
  One short paragraph that sets the scene (markdown-lite: **bold**, `code`).
steps:
  - title: Short imperative title
    body: >
      What to do and why, 1-4 sentences. Teach the technique, don't give the answer.
    tool: terminal            # device | terminal | proxy | files  (panel to open)
    cmd: adb shell pm list packages -3   # optional: pasted into the terminal on click
    check: {type: foreground, package: org.masdojo.vaultbank}   # optional auto-tick
  - title: Submit ...
    check: {type: solved}
```

Check types:

- `foreground` `{package}`: that app is on screen.
- `frida`: frida-server is running on the device.
- `proxy` `{method, path, host, body, status, source: repeater, held: true, edited: true}`:
  a request matching these (regexes) crossed the lab proxy since the lab launched.
  `source: repeater` = the learner replayed it; `held` = they caught it with Intercept;
  `edited` = they changed it in Intercept before forwarding.
- `solved`: the learner has a passed submission (use on the last step).

Steps without a check get a "mark done" button. Aim for 4-7 steps; the last one is
the submission.

## Authoring: putting the challenge on the device

A seeded task's `challenge/generate.py` may return a `device` key next to
`answer` / `files`. The agent applies it at launch (and on Reset app data /
Relaunch):

```python
"device": {
    # Written into the device as root, then chowned to the app (owner "app") and
    # restorecon'd. "{pkg}" is the task's app package (VaultBank by default).
    "files": [
        {"path": "/data/data/{pkg}/shared_prefs/session.xml", "content": xml},
        {"path": "/sdcard/Download/export.bin", "content": data, "owner": "shell", "mode": "664"},
    ],
    # Emitted into the device log with `log -p <prio> -t <tag> <msg>`.
    "logcat": [{"tag": "VaultBank-Net", "prio": "D", "msg": "..."}],
    # Requests the app "sends" right after launch: sent FROM the device through
    # the lab proxy, so they show up in HTTP history like real app traffic.
    # Write ordinary raw requests (origin-form + Host). `CONNECT host:443` lines
    # to other hosts appear as TLS tunnels. Hosts on 10.0.2.2 reach the host machine
    # (10.0.2.2:8091 = vulnapi). Hosts under .example / .test / .invalid never
    # leave the laptop: they get `response` if given, else a generic 200.
    "traffic": [
        {"raw": "POST /v1/login HTTP/1.1\nHost: api.vaultbank.example\n"
                "Content-Type: application/json\n\n{\"user\":\"...\"}",
         "response": {"status": 200, "body": {"token": "..."}}},
        "CONNECT cdn.vaultbank.example:443 HTTP/1.1\nHost: cdn.vaultbank.example:443\n\n",
    ],
}
```

VaultBank reads per-learner values from `files/lab/<name>` in its sandbox when they
exist (`apps/vaultbank/.../LabData.kt`), else falls back to the value compiled into
the APK:

| file | shown by | task |
|------|----------|------|
| `/data/data/{pkg}/files/lab/admin_flag` | `vaultbank://admin` deep link (AdminActivity) | 081 |
| `/data/data/{pkg}/files/lab/provider_row` | row 3 of `content://org.masdojo.vaultbank.provider/accounts` | 083 |
| `/data/data/{pkg}/files/lab/grant` | the ELEVATE broadcast's result data | 084 |

Rules (CI-enforced for value-graded tasks): derive everything from `seed`; the
answer never appears verbatim in `files`; graders keep using
`grade_seeded_recovered`. Put the work on the device or the wire whenever the
scenario allows: the learner should pull, intercept, query or hook, not open a
download.

## The lab terminal

The workstation (`infra/Dockerfile.lab`) has adb, frida/frida-ps/frida-trace,
jadx, apktool, apksigner, zipalign, keytool, sqlite3, openssl, jq, curl, python3,
binutils, xxd, nano/vim. `ANDROID_SERIAL` is set, so `adb` and `frida -U` go to the
lab's device. `http://localhost:8091` is vulnapi. The shared practice APK is at
`/targets/app/MASDojo.apk`. The shell starts in the task workspace with the
learner's generated `files`. It does not contain graders, hints or solutions.
