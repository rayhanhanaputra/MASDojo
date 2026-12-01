<p align="center">
  <img src="docs/assets/banner.png" alt="MASDojo, Mobile App Security Dojo" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Black%20Hat-Arsenal%20Europe%202026-black.svg" alt="Black Hat Arsenal Europe 2026">
  <img src="https://github.com/rayhanhanaputra/MASDojo/actions/workflows/ci.yml/badge.svg" alt="CI">
  <img src="https://img.shields.io/badge/license-Apache--2.0-blue.svg" alt="License">
  <img src="https://img.shields.io/badge/OWASP-MASVS%20%2F%20MASTG-green.svg" alt="MASVS / MASTG">
</p>

# MASDojo, Mobile App Security Dojo

> Presented at **Black Hat Arsenal, Europe 2026**.

## About

MASDojo is a free, self-hosted lab for learning Android app pentesting.

- **Hands-on:** 30 challenges built on OWASP MASVS and MASTG, from reading an APK
  to bypassing root detection and SSL pinning.
- **Auto-graded:** you submit your work, a grader checks it (on a real Android
  emulator when needed) and shows you exactly which checks passed.
- **Runs on a laptop:** one command (`make solo`), no cloud and no login.

<p align="center">
  <img src="docs/assets/demo.gif" alt="MASDojo demo: pick a task, submit a solution, and watch a real emulator grade it live" width="100%">
</p>

## How the grading loop works

For tasks that need a device, the runner boots a real Android emulator, restores
a clean snapshot, installs the target APK, applies your submission, and grades
the result on the live device. This is the core idea of MASDojo: the emulator is
the answer key, so a task is complete only when a real run verifies your solution,
not when you decide you got it.

Many tasks also grade in dry run mode straight from committed artifacts (decoded
resources, prefs and log and backup dumps, real encrypted blobs, captured
traffic). That means you can work through most of the curriculum on a plain
laptop, with no emulator and no build toolchain, and still get the same
pass or fail verdict.

## What makes it different

1. **Graders, not self assessment.** A task is done when its grader passes. Every
   verdict lists the checks it ran, so a pass is always explainable.
2. **The emulator is the answer key.** Device backed tasks are verified on a real
   Android emulator, so you cannot fake a result. A Frida hook is graded by
   running the app twice, baseline (must be locked) and hooked (must unlock), so a
   pass is attributable to your script.
3. **A live grading console.** For device backed tasks the runner streams every
   step of the pipeline (snapshot restore, `adb install`, Frida injection,
   mitmproxy capture, and each check) so the final verdict is traceable to what
   produced it.
4. **Nothing to copy.** Every task graded on a submitted value is seeded per
   learner: your files, your personal APK, your live-API flags, and your Pulse
   device token all differ from everyone else's, and no answer is committed to
   the repo (CI enforces both). Technique tasks are graded on behaviour on the
   device, so a copied flag can't pass them either.
5. **Signed, portable proof.** Every verdict can be downloaded as an Ed25519-signed
   proof (checks plus the evidence bundle: baseline and hooked logcat, Frida
   trace, timeline). Anyone can verify it offline with
   `python infra/verify_proof.py proof.json --instance <url>`.
6. **An adaptive path.** Tasks form a prerequisite graph across twelve modules. A
   pathway engine recommends your next task based on what you have mastered, how
   many hints you used, and how long you took.
7. **An optional AI mentor (bring your own key).** Plug in your own Anthropic or
   OpenAI key, or point it at any OpenAI compatible gateway, to unlock tiered
   Socratic hints, plain language explanations of a smali or Frida error, and a
   remediation review after you pass. It also plays adversary: "let the AI try"
   has the model propose a solution that the grader judges live, so you watch an
   unverified model answer fail (it never counts toward your progress). Keys are encrypted at rest and used only on
   the server, and the platform is fully functional without a key.
8. **Defensive education only.** Every target app is an intentionally vulnerable
   training artifact authored in this repository. There is no real malware and no
   third party or copyrighted app.

## Quickstart

### On your own laptop (workshop or solo mode), no cloud and no login

Everything runs locally, and live Frida or RASP grading uses your own machine's
Android emulator, so you do not need a nested virtualization host. Full setup and
troubleshooting live in [`docs/preflight.md`](docs/preflight.md) and
[`docs/local-mode.md`](docs/local-mode.md).

```bash
git clone <your-fork-url> masdojo && cd masdojo
make doctor        # check your machine has everything, and report what is missing
make solo          # open http://localhost:5173, no login, straight into the curriculum
```

`make solo` already covers Lab 1 (reverse engineering and secrets) and Lab 3 (API
abuse), neither of which needs an emulator. For Lab 2 (live Frida and RASP), add a
local device:

```bash
make dev           # docker, the stack, the emulator (created on first run), lab agent, grader
make dev-status    # what is running
make dev-logs      # follow the lab agent and grader
make dev-down      # stop the agents (ALL=1 also stops the stack and the emulator)
```

`make dev` is safe to re-run, for example after a reboot: it starts only what is
not running, boots the existing AVD instead of recreating it, and runs the lab
agent and grader in the background (pids and logs in `.run/`). The pieces are
still there on their own: `make avd-up`, `make runner-host`, `make lab-host`.

Then open any task. You get one full-screen workspace:

- **Mission**: the task's steps, ticked off live as the lab sees you do them
  (the app is on screen, frida-server answers, the request crossed your proxy, you
  replayed it in Repeater, the grader passed).
- **Device**: the emulator itself, in the browser. Click, swipe and type on it.
  The task's app is already installed and launched, and your per-learner data is
  already planted on it (prefs in the app sandbox, log lines, backups, the app's
  own traffic).
- **Terminal**: a shell with adb, frida, jadx, apktool, apksigner, sqlite3 and
  openssl, wired to that device, opening in a folder with your files for the task.
- **Proxy**: the device is routed through it. HTTP history, Intercept (hold, edit,
  forward or drop), and Repeater.

See [`docs/lab.md`](docs/lab.md) for how it works and how to author a task's lab.

### Hosted, for multiple users

The grading runner boots an Android emulator, so it needs a host with KVM enabled
(nested virtualization). The database, Redis, backend, and frontend run anywhere
Docker runs. See [Runner and KVM](#runner-and-kvm) below.

```bash
git clone <your-fork-url> masdojo && cd masdojo
make env           # write .env with fresh JWT and master key secrets
make apps          # build the vulnerable target APKs (in Docker, no host SDK needed)
make up            # start the full stack: db, redis, backend, frontend, runner
```

Then open <http://localhost:5173>, register a local account, and start at
Module 0.

If you do not have a KVM host (for example on a Mac), everything except the
emulator runner still runs:

```bash
make up-core       # db, redis, backend, frontend, without the runner
```

You can still browse the whole interface and use the AI mentor. To exercise the
grading loop without an emulator, run the runner in dry run mode, which grades
`flag` and `static_assert` tasks against server side expected values. For the full
emulator path on a KVM box, see [`docs/deploy-kvm.md`](docs/deploy-kvm.md).

To enable the AI mentor, open Settings, then AI Key, and save an Anthropic or
OpenAI key. For a custom endpoint (a proxy or an OpenAI compatible gateway), set
`OPENAI_BASE_URL` and `OPENAI_MODEL` (or the `ANTHROPIC_*` equivalents) in `.env`.
See [`.env.example`](.env.example) for every option.

## Architecture

```
        +------------+        +------------------------------+
        |  frontend  |  HTTP  |            backend            |
        | React + TS | <----> |   FastAPI, auth, pathway      |
        +------------+        |   engine, mentor proxy        |
                              +------+----------------+-------+
                                     |                |
                             +-------v------+  +-------v------+
                             |  PostgreSQL  |  |    Redis     |
                             | users, tasks |  |   grading    |
                             | submissions  |  |  job queue   |
                             +--------------+  +-------+------+
                                                       | consumes jobs
                                              +--------v---------+
                                              |      runner      |  KVM host
                                              | AVD, adb, Frida  |
                                              | mitmproxy, grader|
                                              +------------------+
```

| Component | Stack | Responsibility |
|-----------|-------|----------------|
| `frontend/` | React, TypeScript, Vite, Tailwind | Dashboard skill map, task view, hint panel, live grading, bring your own key settings |
| `backend/` | FastAPI, SQLAlchemy, Pydantic, loguru | Auth (JWT), task API, pathway engine, AI mentor proxy, key management |
| `runner/` | Python worker | Boots and snapshots the AVD, installs the APK, injects Frida, captures with mitmproxy, runs graders |
| `tasks/` | YAML and Python graders | Self contained curriculum task packages |
| `apps/` | Kotlin | Source for the intentionally vulnerable training apps |
| `infra/` | Docker | Compose files, Dockerfiles, AVD build, seed scripts |
| `docs/` | Markdown | Architecture, authoring guide, MASVS coverage, demo assets |

Design notes live in [`docs/architecture.md`](docs/architecture.md).

## Curriculum

There are twelve modules, numbered 0 to 11, ordered so each one builds the
prerequisites for the next, and together they cover all eight MASVS v2 categories.
The full mapping is in [`docs/masvs-coverage.md`](docs/masvs-coverage.md).

| Module | Domain | MASVS focus |
|--------|--------|-------------|
| 0. Foundations and Tooling | `foundations` | MASVS-CODE (awareness) |
| 1. Static Analysis and RE | `static-re` | MASVS-STORAGE-1, MASVS-CODE |
| 2. Local Data Storage | `storage` | MASVS-STORAGE-1/2 |
| 3. Cryptography | `crypto` | MASVS-CRYPTO-1/2 |
| 4. Dynamic Instrumentation | `rasp-bypass` | MASVS-RESILIENCE (intro) |
| 5. Network and Interception | `network` | MASVS-NETWORK-1/2 |
| 6. SSL Pinning Bypass | `rasp-bypass` | MASVS-NETWORK-2, MASVS-RESILIENCE |
| 7. Auth and API Abuse | `api-dynamic` | MASVS-AUTH-1/2 |
| 8. Platform Interaction and IPC | `platform` | MASVS-PLATFORM-1/2/3 |
| 9. RASP and Anti Tampering | `rasp-bypass` | MASVS-RESILIENCE-1 through 4 |
| 10. Privacy and Data Sharing | `privacy` | MASVS-PRIVACY-1 |
| 11. Capstone | `capstone` | Cross MASVS |

All 30 tasks ship a grader that verifies the technique was applied, not just that
a flag matched. The 20 value-graded tasks are seeded per learner, solved from the
files the platform generates for you (decoded resources, prefs, log and backup
dumps, real ciphertext, your personal APK), by exploiting the live vulnerable
API, or by intercepting your own device token (`005`, verified on the
emulator). The 10 technique tasks (Frida hooks, RASP bypasses, patch and re-sign)
are graded behaviourally on a live rooted emulator.

Module 9 is a full tour of Runtime Application Self Protection techniques. It
covers root detection, emulator and sandbox detection, debugger detection through
ptrace and TracerPid (backed by a real native self ptrace guard, not a toy check),
anti Frida instrumentation detection, signature and tamper integrity checks,
string encryption as an anti analysis layer, and a local Play Integrity style
attestation stub. Each one is its own task with its own bypass.

Adding a new comparison grader is usually a one line change through
[`runner/runner/graders.py`](runner/runner/graders.py). See
[`tasks/_template/`](tasks/_template/) and [`docs/authoring.md`](docs/authoring.md)
for the full authoring workflow.

## Grading model

Each task declares a `success_type`. The runner returns a
`GradeResult(passed, evidence, checks, score)`.

| `success_type` | What you submit | What the grader asserts |
|----------------|-----------------|-------------------------|
| `flag` | A string | Constant time match against *your* seeded value |
| `static_assert` | An extracted value such as a secret or an endpoint | Matches the value in *your* target |
| `frida_assert` | A Frida script | Baseline run is locked, your hooked run unlocks: the guard was flipped at runtime |
| `network_assert` | An intercepted value | The traffic was observed through mitmproxy and carried *your* value |
| `patch_assert` | A patched, re-signed APK | Your build installs and the gated path unlocks at runtime |

Every grading job is sandboxed, network restricted, and given a hard timeout.

## Runner and KVM

The emulator runner needs hardware accelerated virtualization.

- A Linux host with `/dev/kvm` is the supported path. The runner container is
  launched with `--device /dev/kvm`.
- If KVM is not available inside containers, run the runner on bare metal against
  the same Redis and Postgres. See
  [`docs/architecture.md`](docs/architecture.md#runner-on-bare-metal).

## Adding a task

Copy [`tasks/_template/`](tasks/_template/) to a new directory under `tasks/`.
The authoring workflow, which covers the `task.yaml` schema, the grader contract,
the hint tiers, and building the target app, is documented in
[`docs/authoring.md`](docs/authoring.md).

## License

[Apache-2.0](LICENSE).
