# 001 - Find the Hardcoded API Secret  ⭐ reference task

**Grader type:** `static_assert` (seeded per learner) · **MASVS:** MASVS-STORAGE-1

## The vulnerability
The all-in-one target `apps/vaultbank` hardcodes an API key
(`BuildConfig.API_KEY`, read by `ApiConfig`). Anyone with the APK can decompile
it and lift the key.

## Per-learner target
Each learner gets **their own** `MASDojo-yours.apk` in their lab workspace (also
a challenge file). The backend builds it on the fly from `apps/vaultbank/MASDojo.apk`
(`backend/app/services/personal_apk.py`): the shipped key string in the dex is
replaced with one derived from the learner's seed (same length), and the dex
header's SHA-1 signature and Adler-32 checksum are recomputed, so jadx/apktool
open it like the original. It is a decompile-only copy (not re-signed).

## How the grader proves it
`challenge/generate.py` regenerates the learner's key from their seed and the
grader compares (constant-time). The key compiled into the shared APK and the
public repo never passes, nor does another learner's.

## Rebuilding the target
```bash
infra/build-apps.sh vaultbank   # -> apps/vaultbank/MASDojo.apk
```
`SHIPPED_KEY` in `challenge/generate.py` must equal the key compiled into
`apps/vaultbank` (`build.gradle.kts`), or personalisation refuses to serve.
