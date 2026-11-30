from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet


def load_key(key: str, key_file: Path) -> bytes:
    """Use CREDENTIAL_KEY if set; otherwise create (once) and reuse a key file for local development."""
    if key:
        return key.encode()
    if not key_file.exists():
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_bytes(Fernet.generate_key())
        os.chmod(key_file, 0o600)
    return key_file.read_bytes().strip()
