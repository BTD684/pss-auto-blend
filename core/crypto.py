"""Password encryption utilities using Fernet symmetric encryption."""

from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet


def _get_or_create_key() -> bytes:
    """Get or create encryption key stored in .pss_key file."""
    key_file = Path.home() / ".pss_key"

    if key_file.exists():
        # Load existing key
        try:
            key = key_file.read_bytes()
            # Validate key format
            Fernet(key)  # Will raise if invalid
            return key
        except Exception:
            # Corrupted key, regenerate
            pass

    # Generate new key
    key = Fernet.generate_key()

    # Save with restrictive permissions
    key_file.write_bytes(key)

    # Set Windows file permissions (user-only read/write)
    try:
        import win32security
        import ntsecuritycon as con

        # Get current user SID
        user, domain, type = win32security.LookupAccountName("", os.getlogin())

        # Create new DACL with only user access
        dacl = win32security.ACL()
        dacl.AddAccessAllowedAce(
            win32security.ACL_REVISION,
            con.FILE_GENERIC_READ | con.FILE_GENERIC_WRITE,
            user
        )

        # Set DACL on file
        sd = win32security.SECURITY_DESCRIPTOR()
        sd.SetSecurityDescriptorDacl(1, dacl, 0)
        win32security.SetFileSecurity(
            str(key_file),
            win32security.DACL_SECURITY_INFORMATION,
            sd
        )
    except Exception:
        # Fallback: best effort, don't fail if permissions can't be set
        pass

    return key


def encrypt_password(plaintext: str) -> str:
    """Encrypt password and return base64-encoded ciphertext.

    Args:
        plaintext: Plain password string

    Returns:
        Base64-encoded encrypted password with "enc:" prefix
    """
    if not plaintext:
        return ""

    # Already encrypted?
    if plaintext.startswith("enc:"):
        return plaintext

    key = _get_or_create_key()
    f = Fernet(key)

    encrypted = f.encrypt(plaintext.encode('utf-8'))
    return "enc:" + encrypted.decode('ascii')


def decrypt_password(ciphertext: str) -> str:
    """Decrypt password from base64-encoded ciphertext.

    Args:
        ciphertext: Encrypted password with "enc:" prefix

    Returns:
        Decrypted plaintext password
    """
    if not ciphertext:
        return ""

    # Not encrypted (plaintext migration case)
    if not ciphertext.startswith("enc:"):
        return ciphertext

    key = _get_or_create_key()
    f = Fernet(key)

    encrypted_bytes = ciphertext[4:].encode('ascii')  # Remove "enc:" prefix
    decrypted = f.decrypt(encrypted_bytes)
    return decrypted.decode('utf-8')


def is_encrypted(password: str) -> bool:
    """Check if password is encrypted (has "enc:" prefix)."""
    return password.startswith("enc:") if password else False


def migrate_plaintext_password(password: str) -> str:
    """Migrate plaintext password to encrypted format.

    Args:
        password: Password (plaintext or already encrypted)

    Returns:
        Encrypted password with "enc:" prefix
    """
    return encrypt_password(password)
