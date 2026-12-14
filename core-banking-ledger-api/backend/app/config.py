import base64
import hashlib
import os


def _resolve_fernet_key(raw_key: str) -> bytes:
    """Return a valid 32-byte urlsafe-base64 Fernet key for dev or production."""
    raw = raw_key.strip()
    if raw:
        try:
            decoded = base64.urlsafe_b64decode(raw.encode("utf-8"))
            if len(decoded) == 32:
                return raw.encode("utf-8")
        except Exception:
            pass
        digest = hashlib.sha256(raw.encode("utf-8")).digest()
        return base64.urlsafe_b64encode(digest)
    digest = hashlib.sha256(b"core-banking-local-dev-pii-key").digest()
    return base64.urlsafe_b64encode(digest)


class Settings:
    def __init__(self) -> None:
        self.database_url = os.getenv(
            "DATABASE_URL",
            "postgresql://bank_user:bank_dev_password@localhost:5432/core_ledger",
        )
        self.jwt_secret_key = os.getenv(
            "JWT_SECRET_KEY",
            "dev-only-jwt-secret-change-in-prod-32bytes",
        )
        self.jwt_algorithm = os.getenv("JWT_ALGORITHM", "HS256")
        self.jwt_expire_minutes = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
        self.pii_encryption_key = _resolve_fernet_key(
            os.getenv("PII_ENCRYPTION_KEY", "ZmFrZS1kZXYta2V5LTMyLWJ5dGVzLWZvci1sb2NhbC0=")
        )
        self.default_currency = os.getenv("DEFAULT_CURRENCY", "IDR")


settings = Settings()
