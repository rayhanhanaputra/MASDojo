"""Seeded challenge generator for 032 — Break Weak Crypto (AES-ECB, baked-in key).

Per learner: a random 16-byte AES key, XOR-obfuscated with a random mask in the
decompiled class (served to the workspace), and the flag encrypted in ECB mode.
The ciphertext is stored in VaultBank's private sandbox on the lab device
(`device.files`), so the learner pulls it with adb. The flag is never in any
file — the learner must de-obfuscate the key and decrypt.
"""

from __future__ import annotations

import base64
import random
from typing import Any

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    key = bytes(rng.choice(b"abcdefghijklmnopqrstuvwxyz0123456789_") for _ in range(16))
    mask = rng.randrange(0x21, 0x7F)
    k_enc = bytes(b ^ mask for b in key).hex()
    flag = "FLAG{3cb_l3aks_th3_p3ngu1n_" + "".join(
        rng.choice("0123456789abcdef") for _ in range(10)
    ) + "}"
    padder = padding.PKCS7(128).padder()
    pt = padder.update(flag.encode()) + padder.finalize()
    enc = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    blob = base64.b64encode(enc.update(pt) + enc.finalize()).decode()

    java = (
        "// Decompiled with jadx — com.vaultbank.crypto.CryptoUtil\n"
        "// The vault uses AES in ECB mode with a *hardcoded* key (both are the weakness:\n"
        "// ECB has no IV and leaks block structure; a baked-in key means anyone with the\n"
        "// APK can decrypt). The key bytes are XOR-obfuscated in the binary.\n"
        "class CryptoUtil {\n"
        f'    private static final String K_ENC = "{k_enc}";   // hex\n'
        f"    private static final int    K_XOR = 0x{mask:02x};\n"
        "\n"
        "    static byte[] key() {\n"
        "        byte[] k = hexToBytes(K_ENC);\n"
        "        for (int i = 0; i < k.length; i++) k[i] ^= K_XOR;   // -> the 16-byte AES key\n"
        "        return k;\n"
        "    }\n"
        "\n"
        "    static String open(byte[] ciphertext) {\n"
        '        Cipher c = Cipher.getInstance("AES/ECB/PKCS5Padding");   // ECB, no IV\n'
        '        c.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key(), "AES"));\n'
        "        return new String(c.doFinal(ciphertext));\n"
        "    }\n"
        "}\n"
        "// The app writes the encrypted blob (base64) to its sandbox:\n"
        "//   /data/data/org.masdojo.vaultbank/files/weak.enc\n"
    )
    return {
        "answer": flag,
        "files": {"decompiled/CryptoUtil.java": java},
        "device": {"files": [{"path": "/data/data/{pkg}/files/weak.enc", "content": blob + "\n"}]},
    }
