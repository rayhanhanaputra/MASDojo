**Full solution.** Reconstruct your AES key from `CryptoUtil`: hex-decode `K_ENC`
and XOR every byte with `K_XOR`. Then AES-ECB-decrypt the base64 ciphertext in
`weak.enc` and strip the PKCS#7 padding:

```python
import base64, re
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
java = open('decompiled/CryptoUtil.java').read()
mask = int(re.search(r"K_XOR = 0x([0-9a-f]+)", java).group(1), 16)
key = bytes(b ^ mask for b in bytes.fromhex(re.search(r'K_ENC = "([0-9a-f]+)"', java).group(1)))
d = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
pt = d.update(base64.b64decode(open('weak.enc').read())) + d.finalize()
print(pt[:-pt[-1]].decode())
```
The plaintext is your `FLAG{3cb_l3aks_th3_p3ngu1n_…}`. Lesson: ECB + a hardcoded
key is trivially reversible by anyone with the app.
