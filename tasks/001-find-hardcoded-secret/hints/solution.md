**Full solution.**

1. Download **your** copy of the app, `MASDojo-yours.apk`, from this task's
   challenge files (its API key is unique to you), and decompile it:
   ```bash
   jadx -d vaultbank_src MASDojo-yours.apk
   ```
2. The app embeds its API key as a `BuildConfig` field (`API_KEY`), read by
   `ApiConfig` to build the `Bearer` header:
   ```
   grep -rn "msd_live_sk_" vaultbank_src/
   ```
3. Submit the `msd_live_sk_<32 hex>` value you found in the **value** field. It
   is different for every learner: a key from someone else's copy, the shared
   `MASDojo.apk`, or the public repo will not pass.

**Why this is a finding.** Per MASVS-STORAGE-1, secrets must not be stored in
the app package. A hardcoded API key can be extracted by anyone with the APK and
used to impersonate the app against the backend. The fix is to keep the secret
server-side and have the backend mint short-lived, scoped tokens for the client.
