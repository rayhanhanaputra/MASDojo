# MASDojo Demo Script

A ~5-minute walkthrough for Black Hat Arsenal / DEF CON Demo Labs. Pre-build the
images and pre-boot the AVD snapshot so grading is snappy on stage.

> **GIF/screenshot slot:** capture this flow into `docs/assets/demo.gif` and link
> it from the README's screenshot slot before submission.

## Setup (before the talk)

```bash
cp .env.example .env
# set JWT_SECRET and MASTER_KEY to fresh random values
docker compose up --build -d        # db, redis, backend, frontend, runner
infra/build-apps.sh                 # build the three reference target APKs
```

Confirm the runner booted the AVD and saved its clean snapshot (runner logs:
"saved AVD snapshot 'masdojo_clean'").

## The pitch (30s)

> "Most security training grades you on the honor system. MASDojo grades you on a
> real Android emulator. When you think you've solved a task, it boots a device,
> installs the vulnerable app, applies your exploit, and tells you PASS or FAIL
> with evidence. It's self-hosted, MASVS/MASTG-aligned, and the AI mentor is
> bring-your-own-key - so it's free to run."

## The flow

1. **Register** a fresh account → land on the **skill map**. Point out the
   prerequisite DAG: most tasks are locked; module 0 is the entry point. Note the
   recommended-next card.

2. **Static (03 Find the Hardcoded API Secret).** In a terminal, decompile the
   learner-specific `MASDojo-yours.apk`, recover its API key, and submit it. Show
   the exact-match check and explain that another learner's key cannot pass.

3. **Frida (08 Root Detection Bypass).** Use the workspace Files pane to create:
   ```js
   Java.perform(function () {
     Java.use("org.masdojo.vaultbank.RootDetector")
         .isCompromised.implementation = function () { return false; };
   });
   ```
   Submit the file. The runner verifies VaultBank is locked at baseline and
   unlocked after the hook on the real device.

4. **Network (26 Intercept and Capture the API Call).** Submit the device token
   captured from Pulse telemetry. The runner proxies the emulator, triggers the
   companion app, and confirms the captured value.

5. **AI mentor (BYOK).** Open **Settings**, paste an Anthropic/OpenAI key (Test &
   Save → masked, encrypted at rest). Back in a task, hit **✦ AI hint** to show the
   Socratic, tier-aware hint, and **Explain this** on a smali snippet. Note: no
   key → features hidden, grader still works.

6. **Profile.** Show domain mastery bars and the score, driven by hints used and
   attempts.

## Close (15s)

> "Three reference tasks prove all four grader types end to end; the rest of the
> ten-module curriculum is scaffolded and ready to fill in. Apache-2.0, one command
> to stand up. Add your own tasks with `tasks/_template/`."
