**Full solution.** Of the startup requests in HTTP history, `POST /collect` to `in.thirdparty-metrics.example` sends `"u":"<base64(email)>"` - PII shared with a third-party tracker (a data-minimization/privacy violation). Decode:
```bash
echo '<U>' | base64 -d; echo
```
Submit the email. Seeded per learner. The app's own `api.vaultbank.example` request and the ad SDK request are decoys - only the tracker leaks PII.
