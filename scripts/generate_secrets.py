"""Generate fresh cryptographic SECRET_KEY and Fernet ENCRYPTION_KEY for cloud env config."""

import secrets

from cryptography.fernet import Fernet


def main() -> None:
    print("# Copy these generated values into your cloud environment variables (Render/Railway/Cloud Run):")
    print(f"SECRET_KEY={secrets.token_urlsafe(48)}")
    print(f"ENCRYPTION_KEY={Fernet.generate_key().decode()}")


if __name__ == "__main__":
    main()
