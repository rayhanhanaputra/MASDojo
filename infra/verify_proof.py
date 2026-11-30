#!/usr/bin/env python3
"""Verify a MASDojo proof-of-technique bundle offline.

    python infra/verify_proof.py masdojo-proof-009-...json
    python infra/verify_proof.py proof.json --key-id 1a2b3c4d5e6f7a8b   # pin the issuing instance
    python infra/verify_proof.py proof.json --instance http://localhost:8000

Checks the Ed25519 signature over the canonical proof, every evidence item's
SHA-256, and (optionally) that the signing key is the instance you trust. Needs
only `cryptography` (pip install cryptography). Exit code 0 = valid.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import urllib.request

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

FORMAT = "masdojo-proof/v1"


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def key_id(pub_b64: str) -> str:
    return hashlib.sha256(base64.b64decode(pub_b64)).hexdigest()[:16]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("proof", help="path to the downloaded proof JSON")
    ap.add_argument("--key-id", help="expected signing key id (pins the issuing instance)")
    ap.add_argument("--instance", help="MASDojo base URL; fetch and pin its /proof/public-key")
    args = ap.parse_args()

    with open(args.proof, encoding="utf-8") as fh:
        doc = json.load(fh)
    proof, sig = doc.get("proof"), doc.get("signature") or {}
    if not isinstance(proof, dict) or sig.get("alg") != "Ed25519":
        print("INVALID: not a MASDojo proof (missing proof or unsupported alg)")
        return 1
    if proof.get("format") != FORMAT:
        print(f"INVALID: unknown format {proof.get('format')!r}")
        return 1

    pinned = args.key_id
    if args.instance:
        with urllib.request.urlopen(args.instance.rstrip("/") + "/proof/public-key", timeout=10) as r:
            pinned = json.load(r)["key_id"]

    pub_b64 = sig.get("public_key", "")
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64)).verify(
            base64.b64decode(sig.get("value", "")), canonical(proof)
        )
    except (InvalidSignature, ValueError):
        print("INVALID: signature does not match (the proof was altered or forged)")
        return 1

    for item in proof.get("evidence_bundle") or []:
        if hashlib.sha256(item.get("content", "").encode()).hexdigest() != item.get("sha256"):
            print(f"INVALID: evidence item {item.get('label')!r} does not match its hash")
            return 1

    kid = key_id(pub_b64)
    if pinned and kid != pinned:
        print(f"INVALID: signed by key {kid}, but you pinned {pinned} (different instance)")
        return 1

    v, t, s = proof["verdict"], proof["task"], proof["submission"]
    learner = (proof.get("learner") or {}).get("display_name", "?")
    print(f"VALID  signed by key {kid}{' (pinned)' if pinned else ' (unpinned: pass --key-id/--instance to check origin)'}")
    print(f"  task     {t['id']}  {t.get('title') or ''}  MASVS: {', '.join(t.get('masvs') or [])}")
    print(f"  learner  {learner}   submission #{s['id']}  graded {s.get('graded_at')}")
    print(f"  verdict  {v['status'].upper()}{'  (AI-generated attempt)' if s.get('ai_generated') else ''}")
    for c in v.get("checks") or []:
        print(f"    [{'x' if c['passed'] else ' '}] {c['name']}")
    labels = [e["label"] for e in proof.get("evidence_bundle") or []]
    if labels:
        print(f"  evidence {len(labels)} item(s): {', '.join(labels)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
