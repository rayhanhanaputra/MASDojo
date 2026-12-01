**Full solution.** The token is cached base64-encoded in VaultBank's prefs on the device:
```bash
adb shell cat /data/data/org.masdojo.vaultbank/shared_prefs/auth.xml
echo '<auth_token value>' | base64 -d; echo
```
Submit the `sk_live_…` token. Seeded per learner - no shared answer. Lesson: base64 in local storage is still cleartext storage of a secret, and the sandbox only protects it from other apps, not from root, backups or a lost phone.
