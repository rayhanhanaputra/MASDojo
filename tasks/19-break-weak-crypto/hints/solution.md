**Full solution.** Reconstruct your AES key from `CryptoUtil`: hex-decode `K_ENC`
and XOR every byte with `K_XOR`. Pull the ciphertext from the app's sandbox and
AES-ECB-decrypt it (openssl strips the PKCS#7 padding):

```bash
adb pull /data/data/org.masdojo.vaultbank/files/weak.enc .
ENC=$(grep -o 'K_ENC = "[0-9a-f]*"' decompiled/CryptoUtil.java | cut -d'"' -f2)
MASK=$(grep -o 'K_XOR = 0x[0-9a-f]*' decompiled/CryptoUtil.java | cut -d' ' -f3)
KEY=$(python3 -c "print(bytes(b ^ $MASK for b in bytes.fromhex('$ENC')).hex())")
base64 -d weak.enc | openssl enc -d -aes-128-ecb -K "$KEY"; echo
```
The plaintext is your `FLAG{3cb_l3aks_th3_p3ngu1n_…}`. Lesson: ECB + a hardcoded
key is trivially reversible by anyone with the app.
