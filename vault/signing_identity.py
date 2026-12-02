from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def load_or_create_signing_key(key_path, password):
    """Load an encrypted Ed25519 key or create it if it does not exist."""

    if not isinstance(password, str) or len(password) < 12:
        raise ValueError("Signing-key password must be at least 12 characters.")

    key_path = Path(key_path)
    key_path.parent.mkdir(parents=True, exist_ok=True)
    password_bytes = password.encode("utf-8")

    if key_path.exists():
        private_key = serialization.load_pem_private_key(
            key_path.read_bytes(),
            password=password_bytes,
        )

        if not isinstance(private_key, Ed25519PrivateKey):
            raise TypeError("Stored signing key is not an Ed25519 key.")

        return private_key

    private_key = Ed25519PrivateKey.generate()

    encrypted_key = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(
            password_bytes
        ),
    )

    with key_path.open("xb") as key_file:
        key_file.write(encrypted_key)

    return private_key
