"""A shareable, signed certificate for one passed submission.

The signed proof document is stored at issue time and served at a public,
unguessable URL. Anyone opening the link sees the verdict re-verified against
this instance's key; nobody has to download or handle a file. The owner can
revoke the link at any time by deleting the row.
"""

from __future__ import annotations

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Certificate(Base, TimestampMixin):
    __tablename__ = "certificates"

    # Random URL-safe token: the public link is /verify/<id>.
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    submission_id: Mapped[int] = mapped_column(
        ForeignKey("submissions.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # The signed proof ({"proof", "signature"}) exactly as issued.
    document: Mapped[dict] = mapped_column(JSON, nullable=False)
