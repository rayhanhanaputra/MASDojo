**Full solution.** Take the 32 hex characters after `msd_live_sk_` in your
`decompiled/BuildConfig.java` as the AES-128 key. Pull your blob from the app's
sandbox (base64; the first 16 bytes are the IV) and decrypt:

```bash
HEX=$(grep -o 'msd_live_sk_[0-9a-f]\{32\}' decompiled/BuildConfig.java | cut -c13-)
adb pull /data/data/org.masdojo.vaultbank/files/secret.enc .
base64 -d secret.enc > blob.bin
IV=$(head -c16 blob.bin | xxd -p)
tail -c +17 blob.bin | openssl enc -d -aes-128-cbc -K "$HEX" -iv "$IV"; echo
```
→ `FLAG{d3crypt_w1th_r3c0v3r3d_k3y_…}`, unique to you. You can only get it by
actually decrypting your own blob; submit it.
