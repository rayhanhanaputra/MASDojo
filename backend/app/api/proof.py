"""Public endpoints for proof-of-technique verification.

Both are deliberately unauthenticated: a recruiter, instructor, or CTF organiser
holding a learner's downloaded proof should be able to check it without an
account on this instance.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import proof as proof_service

router = APIRouter(prefix="/proof", tags=["proof"])

# A proof with a full evidence bundle is a few hundred KB at most.
_MAX_PROOF_BYTES = 2 * 1024 * 1024


@router.get("/public-key")
def public_key(db: Session = Depends(get_db)) -> dict[str, str]:
    """This instance's signing key: pin `key_id` to check a proof's origin."""
    return proof_service.public_key_info(db)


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
