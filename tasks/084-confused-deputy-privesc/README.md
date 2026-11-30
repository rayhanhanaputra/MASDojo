# 084-confused-deputy-privesc - Confused-Deputy Privilege Re-Delegation

**Grader type:** `flag` (seeded) · **MASVS:** MASVS-PLATFORM-1 · **MASTG:** MASTG-TECH-0029 · status: **implemented**

## The vulnerability
`org.masdojo.vaultbank.GrantReceiver` (in `apps/vaultbank`) is a "privilege
helper" `BroadcastReceiver` exported with **no `android:permission`** and no
caller verification. Its `onReceive()` performs a privileged action - minting an
elevation grant that unlocks the admin capability - for *whoever* sends the
`org.masdojo.vaultbank.action.ELEVATE` intent. A lower-privileged caller (another
app, or `adb shell am broadcast`) can therefore obtain an effect it should never
have: the app re-delegates its own privilege to the caller. This is a userland
confused-deputy / permission re-delegation local escalation, confined entirely to
the training app - no kernel, no CVE, no real privilege boundary crossed.

The secure version guards the receiver with a signature-level permission and
checks the caller, or simply does not export a privilege-granting action.

## How the grader proves it
The challenge is seeded per-learner (`challenge/generate.py`): the lab plants the
learner's grant into VaultBank's sandbox (`files/lab/grant`, read by `LabData`), so
it is only obtainable by invoking the unguarded receiver on the device.
`grader/grade.py` (`grade_seeded_recovered`) regenerates that learner's grant and
constant-time compares.

```bash
adb shell am broadcast -a org.masdojo.vaultbank.action.ELEVATE \
  --es requester attacker -n org.masdojo.vaultbank/.GrantReceiver
# Broadcast completed: result=0, data="<grant>"
```

## Rebuilding the target
```bash
infra/build-apps.sh vaultbank
```
