**Full solution.** Take the 32 hex characters after `msd_live_sk_` in your
`decompiled/BuildConfig.java` as the AES-128 key, and decrypt your `secret.enc`
(base64; the first 16 bytes are the IV):

```python
import base64, re
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
hexkey = re.search(r"msd_live_sk_([0-9a-f]{32})", open('decompiled/BuildConfig.java').read()).group(1)
blob = base64.b64decode(open('secret.enc').read())
iv, ct = blob[:16], blob[16:]
d = Cipher(algorithms.AES(bytes.fromhex(hexkey)), modes.CBC(iv)).decryptor()
pt = d.update(ct) + d.finalize()
print(pt[:-pt[-1]].decode())
```
→ `FLAG{d3crypt_w1th_r3c0v3r3d_k3y_…}`, unique to you. You can only get it by
actually decrypting your own blob; submit it.
