"""User accounts: registration, password hashing and authentication.

Passwords are never stored. Each one is hashed with PBKDF2-HMAC-SHA256 and a
random 16-byte salt, using the standard library only. The stored format is
self-describing, so the iteration count can be raised later without breaking
existing accounts:

    pbkdf2_sha256$<iterations>$<salt hex>$<hash hex>
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from dataclasses import dataclass
from typing import Optional

from . import config
from .db import transaction
from .models import ValidationError

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000  # OWASP 2023 recommendation for PBKDF2-HMAC-SHA256
SALT_BYTES = 16

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")
MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 128

# Hash of a random password, verified against when the username doesn't exist,
# so a failed login takes the same time whether or not the account exists.
_DUMMY_HASH: Optional[str] = None


@dataclass(frozen=True)
class User:
    id: int
    username: str


def hash_password(password: str, iterations: Optional[int] = None) -> str:
    iterations = iterations or ITERATIONS
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{ALGORITHM}${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, hash_hex = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), hash_hex)


def validate_credentials(username: str, password: str) -> str:
    """Check the rules for a new account. Returns the cleaned username."""
    username = (username or "").strip()
    if not USERNAME_RE.match(username):
        raise ValidationError(
            "Username must be 3–30 characters: letters, numbers, '.', '_' or '-'."
        )
    if len(password or "") < MIN_PASSWORD_LEN:
        raise ValidationError(f"Password must be at least {MIN_PASSWORD_LEN} characters.")
    if len(password) > MAX_PASSWORD_LEN:
        raise ValidationError(f"Password must be at most {MAX_PASSWORD_LEN} characters.")
    if password.lower() == username.lower():
        raise ValidationError("Password must not be the same as the username.")
    return username


def create_user(conn: sqlite3.Connection, username: str, password: str) -> User:
    """Register a new account and give it the default categories."""
    username = validate_credentials(username, password)
    password_hash = hash_password(password)
    try:
        with transaction(conn):
            cur = conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, password_hash),
            )
            user_id = int(cur.lastrowid)
            conn.executemany(
                "INSERT INTO categories (user_id, name, color) VALUES (?, ?, ?)",
                [(user_id, name, color) for name, color in config.DEFAULT_CATEGORIES],
            )
    except sqlite3.IntegrityError:
        raise ValidationError("That username is already taken.") from None
    return User(user_id, username)


def authenticate(conn: sqlite3.Connection, username: str, password: str) -> Optional[User]:
    """Return the user if the credentials are valid, otherwise None."""
    global _DUMMY_HASH
    row = conn.execute(
        "SELECT id, username, password_hash FROM users WHERE username = ?",
        ((username or "").strip(),),
    ).fetchone()
    if row is None:
        if _DUMMY_HASH is None:
            _DUMMY_HASH = hash_password(secrets.token_hex(16))
        verify_password(password or "", _DUMMY_HASH)
        return None
    if not verify_password(password or "", row["password_hash"]):
        return None
    return User(row["id"], row["username"])


def get_user(conn: sqlite3.Connection, user_id: int) -> Optional[User]:
    row = conn.execute("SELECT id, username FROM users WHERE id = ?", (user_id,)).fetchone()
    return User(row["id"], row["username"]) if row else None


def change_password(
    conn: sqlite3.Connection, user_id: int, current_password: str, new_password: str
) -> None:
    row = conn.execute(
        "SELECT username, password_hash FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None or not verify_password(current_password or "", row["password_hash"]):
        raise ValidationError("Current password is incorrect.")
    validate_credentials(row["username"], new_password)
    with transaction(conn):
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(new_password), user_id),
        )
