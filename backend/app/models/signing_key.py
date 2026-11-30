"""The instance's Ed25519 key that signs proof-of-technique evidence bundles.

One row, created on first use. The private key is stored encrypted under
MASTER_KEY (same Fernet as BYOK keys); the public key is published at
/proof/public-key so anyone can verify a downloaded proof offline.
"""

from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

SIGNING_KEY_ID = 1


class SigningKey(Base, TimestampMixin):
    __tablename__ = "signing_keys"

    id: Mapped[int] = mapped_column(primary_key=True, default=SIGNING_KEY_ID)
    # Raw 32-byte Ed25519 public key, base64.
    public_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # Raw 32-byte private key, base64, then Fernet-encrypted under MASTER_KEY.
    private_key_enc: Mapped[str] = mapped_column(Text, nullable=False)
