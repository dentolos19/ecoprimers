"""Fills gaps in the Worker's Python standard library."""

import hashlib


def pbkdf2_hmac(
    hash_name: str,
    password: bytes,
    salt: bytes,
    iterations: int,
    dklen: int | None = None,
) -> bytes:
    from Crypto.Hash import SHA1, SHA256, SHA512
    from Crypto.Protocol.KDF import PBKDF2

    module = {"sha1": SHA1, "sha256": SHA256, "sha512": SHA512}.get(hash_name.lower())
    if module is None:
        raise ValueError(f"Unsupported PBKDF2 hash: {hash_name}")
    return PBKDF2(
        password,
        salt,
        dkLen=dklen or module.digest_size,
        count=iterations,
        hmac_hash_module=module,
    )


def install() -> None:
    """Adds `hashlib.pbkdf2_hmac`, which Werkzeug's password hashing needs and Pyodide builds without."""
    if not hasattr(hashlib, "pbkdf2_hmac"):
        hashlib.pbkdf2_hmac = pbkdf2_hmac
