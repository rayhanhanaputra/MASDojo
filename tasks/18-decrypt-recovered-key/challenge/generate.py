"""Seeded challenge generator for 031 — Decrypt with a Recovered Key.

Per learner: a hardcoded API key (as recovered by decompiling, shown in the
decompiled BuildConfig served to the workspace), and an AES-128-CBC blob
encrypted under the key's hex part. The blob lives where the app stores it: in
VaultBank's private sandbox on the lab device (`device.files`), so the learner
pulls it with adb. The flag is never in any file — only decrypting the blob with
the recovered key yields it.
"""

from __future__ import annotations

import base64
import random
from typing import Any

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def generate(seed: str) -> dict[str, Any]:
    rng = random.Random(seed)
    hex32 = "".join(rng.choice("0123456789abcdef") for _ in range(32))
    api_key = f"msd_live_sk_{hex32}"
    flag = "FLAG{d3crypt_w1th_r3c0v3r3d_k3y_" + "".join(
        rng.choice("0123456789abcdef") for _ in range(10)
    ) + "}"
    iv = bytes(rng.randrange(256) for _ in range(16))
    padder = padding.PKCS7(128).padder()
    pt = padder.update(flag.encode()) + padder.finalize()
    enc = Cipher(algorithms.AES(bytes.fromhex(hex32)), modes.CBC(iv)).encryptor()
    blob = base64.b64encode(iv + enc.update(pt) + enc.finalize()).decode()

    build_config = (
        "// Decompiled with jadx — org.masdojo.vaultbank.BuildConfig (your copy of the app)\n"
        "public final class BuildConfig {\n"
        '    public static final String APPLICATION_ID = "org.masdojo.vaultbank";\n'
        "    public static final boolean DEBUG = true;\n"
        f'    public static final String API_KEY = "{api_key}";\n'
        "}\n"
    )
    params = (
        "algorithm: AES-128-CBC (PKCS7)\n"
        "key: the 32 hex chars of the app's hardcoded API key (msd_live_sk_<32-hex>)"
        " -> bytes.fromhex(...). Recover it from decompiled/BuildConfig.java.\n"
        "ciphertext: base64, stored by the app on the device at\n"
        "  /data/data/org.masdojo.vaultbank/files/secret.enc\n"
        "  (pull it with adb); after base64-decoding, the first 16 bytes are the IV.\n"
    )
    return {
        "answer": flag,
        "files": {
            "crypto_params.txt": params,
            "decompiled/BuildConfig.java": build_config,
        },
        "device": {"files": [{"path": "/data/data/{pkg}/files/secret.enc", "content": blob + "\n"}]},
    }
