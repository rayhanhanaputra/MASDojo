"""Signed, portable proof-of-technique bundles.

A proof is the verdict for one graded submission (checks, evidence text, and the
full evidence bundle: baseline/hooked logcat, Frida trace, timeline) plus who
and what it was for, serialised canonically and signed with the instance's
Ed25519 key. It is self-contained: `infra/verify_proof.py` (or POST
/proof/verify) checks it offline, and the evidence items carry their own
SHA-256 so a single tampered byte breaks verification.

Trust model: the embedded public key lets anyone check integrity; to check
*origin*, compare `key_id` with the instance's published /proof/public-key.
"""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.crypto import decrypt_secret, encrypt_secret
from app.models.signing_key import SIGNING_KEY_ID, SigningKey
from app.models.submission import Submission
from app.models.task import Task
from app.models.user import User

PROOF_FORMAT = "masdojo-proof/v1"
ALG = "Ed25519"


def canonical(obj: Any) -> bytes:
    """Deterministic JSON bytes: what is signed and what is verified."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _sha256(data: str | bytes) -> str:
    raw = data.encode() if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def key_id_for(public_key_b64: str) -> str:
    return _sha256(base64.b64decode(public_key_b64))[:16]


def _load_or_create(db: Session) -> SigningKey:
    row = db.get(SigningKey, SIGNING_KEY_ID)
    if row is not None:
        return row
    priv = Ed25519PrivateKey.generate()
    pub_raw = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    priv_raw = priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    row = SigningKey(
        id=SIGNING_KEY_ID,
        public_key=base64.b64encode(pub_raw).decode(),
        private_key_enc=encrypt_secret(base64.b64encode(priv_raw).decode()),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:  # another worker created it first
        db.rollback()
        row = db.get(SigningKey, SIGNING_KEY_ID)
    return row


def public_key_info(db: Session) -> dict[str, str]:
    row = _load_or_create(db)
    return {"alg": ALG, "key_id": key_id_for(row.public_key), "public_key": row.public_key}


def _private_key(row: SigningKey) -> Ed25519PrivateKey:
    raw = base64.b64decode(decrypt_secret(row.private_key_enc))
    return Ed25519PrivateKey.from_private_bytes(raw)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def build_proof(db: Session, submission: Submission) -> dict[str, Any]:
    """Assemble and sign the portable proof for a finished submission."""
    task = db.get(Task, submission.task_id)
    user = db.get(User, submission.user_id)
    row = _load_or_create(db)
    evidence = [
        {
            "label": str(e.get("label", "")),
            "kind": str(e.get("kind", "")),
            "content": str(e.get("content", "")),
            "sha256": _sha256(str(e.get("content", ""))),
        }
        for e in (submission.evidence_bundle or [])
    ]
    proof = {
        "format": PROOF_FORMAT,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "learner": {"id": user.id, "display_name": user.display_name} if user else None,
        "task": {
            "id": submission.task_id,
            "title": task.title if task else None,
            "masvs": list(task.masvs or []) if task else [],
            "success_type": submission.success_type,
        },
        "submission": {
            "id": submission.id,
            "submitted_at": _iso(submission.created_at),
            "graded_at": _iso(submission.completed_at),
            # The payload itself may be a learner's script; we bind it by hash so
            # the proof commits to exactly what was graded without leaking it.
            "payload_sha256": _sha256(canonical(submission.payload or {})),
            "ai_generated": bool(submission.ai_generated),
        },
        "verdict": {
            "status": submission.status,
            "passed": submission.status == "passed",
            "score": submission.score,
            "summary": submission.evidence or "",
            "checks": [
                {
                    "name": str(c.get("name", "")),
                    "passed": bool(c.get("passed")),
                    "detail": str(c.get("detail", "")),
                }
                for c in (submission.checks or [])
            ],
        },
        "evidence_bundle": evidence,
    }
    sig = _private_key(row).sign(canonical(proof))
    return {
        "proof": proof,
        "signature": {
            "alg": ALG,
            "key_id": key_id_for(row.public_key),
            "public_key": row.public_key,
            "value": base64.b64encode(sig).decode(),
        },
    }


def verify_document(doc: dict[str, Any], trusted_public_key_b64: str | None = None) -> dict:
    """Verify a proof document. Returns {"valid", "reason", "key_id", ...}."""
    try:
        proof = doc["proof"]
        sig = doc["signature"]
        if sig.get("alg") != ALG:
            return {"valid": False, "reason": f"unsupported alg {sig.get('alg')!r}"}
        pub_b64 = trusted_public_key_b64 or sig["public_key"]
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64))
        pub.verify(base64.b64decode(sig["value"]), canonical(proof))
    except InvalidSignature:
        return {"valid": False, "reason": "signature does not match: the proof was altered"}
    except Exception as exc:  # noqa: BLE001 - malformed input of any shape
        return {"valid": False, "reason": f"malformed proof: {exc.__class__.__name__}"}
    for item in proof.get("evidence_bundle") or []:
        if _sha256(item.get("content", "")) != item.get("sha256"):
            return {"valid": False, "reason": f"evidence item {item.get('label')!r} hash mismatch"}
    if proof.get("format") != PROOF_FORMAT:
        return {"valid": False, "reason": f"unknown format {proof.get('format')!r}"}
    return {
        "valid": True,
        "reason": "signature valid",
        "key_id": key_id_for(pub_b64),
        "verdict": proof.get("verdict", {}).get("status"),
        "task_id": proof.get("task", {}).get("id"),
    }


# ── Shareable certificates ────────────────────────────────────────────────────
# A certificate is a proof stored at issue time and served at a public link, so
# a reader verifies it by opening a URL instead of handling a file.

_GRADER_METHOD = {
    "flag": "Recovered value matched",
    "static_assert": "Recovered value matched",
    "frida_assert": "Runtime hook verified on a live device",
    "network_assert": "Intercepted traffic verified",
    "patch_assert": "Patched build verified on a live device",
}


class CertificateError(Exception):
    """Why a certificate cannot be issued, with an HTTP-style status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def issue_certificate(db: Session, submission: Submission):
    """Issue (or return the existing) certificate for a passed submission."""
    import secrets

    from app.models.certificate import Certificate

    if submission.status != "passed":
        raise CertificateError(409, "Only a passed submission can be certified.")
    if submission.ai_generated:
        raise CertificateError(409, "Attempts proposed by the AI mentor are not certified.")
    existing = db.query(Certificate).filter_by(submission_id=submission.id).one_or_none()
    if existing is not None:
        return existing
    cert = Certificate(
        id=secrets.token_urlsafe(18),
        submission_id=submission.id,
        user_id=submission.user_id,
        document=build_proof(db, submission),
    )
    db.add(cert)
    try:
        db.commit()
    except IntegrityError:  # a concurrent request issued it first
        db.rollback()
        return db.query(Certificate).filter_by(submission_id=submission.id).one()
    db.refresh(cert)
    return cert


def certificate_view(db: Session, cert) -> dict[str, Any]:
    """The public, re-verified view of a certificate.

    The signature is checked against THIS instance's key on every read, so a
    stored document that was altered (or signed by another key) shows as not
    valid. Evidence contents (device logs, which can contain task answers) are
    never published: only their labels and the SHA-256 the signature covers.
    """
    ours = public_key_info(db)
    result = verify_document(cert.document, trusted_public_key_b64=ours["public_key"])
    proof = cert.document.get("proof", {}) if isinstance(cert.document, dict) else {}
    task = proof.get("task") or {}
    sub = proof.get("submission") or {}
    verdict = proof.get("verdict") or {}
    learner = proof.get("learner") or {}
    return {
        "id": cert.id,
        "valid": bool(result.get("valid")),
        "reason": "Signature verified with this instance's key."
        if result.get("valid")
        else str(result.get("reason", "Signature could not be verified.")),
        "key_id": ours["key_id"],
        "issued_at": proof.get("issued_at"),
        "learner": learner.get("display_name") or "Learner",
        "task": {
            "id": task.get("id"),
            "title": task.get("title") or task.get("id"),
            "masvs": list(task.get("masvs") or []),
            "method": _GRADER_METHOD.get(str(task.get("success_type")), "Verified by the grader"),
        },
        "submitted_at": sub.get("submitted_at"),
        "graded_at": sub.get("graded_at"),
        "passed": bool(verdict.get("passed")),
        "summary": str(verdict.get("summary") or ""),
        "checks": [
            {"name": str(c.get("name", "")), "passed": bool(c.get("passed"))}
            for c in verdict.get("checks") or []
        ],
        "evidence": [
            {
                "label": str(e.get("label", "")),
                "kind": str(e.get("kind", "")),
                "sha256": str(e.get("sha256", "")),
            }
            for e in proof.get("evidence_bundle") or []
        ],
    }
