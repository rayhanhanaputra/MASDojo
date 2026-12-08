"""Public endpoints for proof-of-technique verification.

Both are deliberately unauthenticated: a recruiter, instructor, or CTF organiser
holding a learner's downloaded proof should be able to check it without an
account on this instance.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Path, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.certificate import Certificate
from app.services import proof as proof_service

router = APIRouter(prefix="/proof", tags=["proof"])

# A proof with a full evidence bundle is a few hundred KB at most.
_MAX_PROOF_BYTES = 2 * 1024 * 1024


@router.get("/public-key")
def public_key(db: Session = Depends(get_db)) -> dict[str, str]:
    """This instance's signing key: pin `key_id` to check a proof's origin."""
    return proof_service.public_key_info(db)


@router.get("/certificates/{certificate_id}")
def certificate(
    certificate_id: str = Path(..., min_length=8, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """A shared certificate, re-verified against this instance's key on every read.

    Public by design (the link is the credential the learner chose to share), but
    unlisted: the id is a random token, and search engines are told not to index it.
    """
    cert = db.get(Certificate, certificate_id)
    if cert is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "This certificate does not exist or was revoked by its owner."
        )
    return JSONResponse(
        proof_service.certificate_view(db, cert),
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
    )


@router.post("/verify")
def verify(doc: dict[str, Any] = Body(...), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Verify a proof's signature and evidence hashes, and say whether it was
    signed by THIS instance."""
    if len(proof_service.canonical(doc)) > _MAX_PROOF_BYTES:
        return {"valid": False, "reason": "proof too large"}
    result = proof_service.verify_document(doc)
    if result.get("valid"):
        mine = proof_service.public_key_info(db)["key_id"]
        result["signed_by_this_instance"] = result.get("key_id") == mine
    return result
