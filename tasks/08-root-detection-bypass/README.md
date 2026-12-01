# 08 - Root Detection Bypass

**Grader type:** `frida_assert` | **MASVS:** MASVS-RESILIENCE-1

## The vulnerability

VaultBank gates a protected path behind `RootDetector.isCompromised()`. The training emulator triggers the check, so the baseline stays locked and logs `MASDOJO_DENIED`. The final verdict is one local boolean that can be replaced at runtime.

## How the grader proves it

1. The runner starts VaultBank without a hook and confirms the rooted emulator is denied.
2. It starts VaultBank with the learner's hook and opens `vaultbank://rasplab`.
3. It requires the denied marker to disappear and `MASDOJO_UNLOCK:<flag>` to appear.

The locked-to-unlocked delta attributes the bypass to the submitted script. The reference hook is stored in `frida/reference_bypass.js` and is not shown to learners.

## Rebuilding the target

```bash
infra/build-apps.sh vaultbank
# copies VaultBank into tasks/08-root-detection-bypass/app/target.apk
```
