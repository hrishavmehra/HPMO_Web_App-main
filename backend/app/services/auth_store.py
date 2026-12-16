"""SQLite persistence store for HPMO user accounts and authentication sessions."""

import hashlib
import hmac
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.core.config import Settings, get_settings
from app.schemas.auth import AuthResponse, SignUpRequest, UserProfile

_PBKDF2_ITERATIONS = 200_000
_SESSION_TTL_DAYS = 30


class EmailAlreadyRegisteredError(ValueError):
    """Raised when attempting to sign up with an already-registered email."""


class InvalidCredentialsError(ValueError):
    """Raised when login email or password does not match."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iter_str, salt_hex, digest_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected_digest = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False

    candidate = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(candidate, expected_digest)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class AuthStore:
    """Thread-safe SQLite store for user registration, login, and bearer sessions."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    organization TEXT,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                )
                """
            )
            conn.commit()

    def _create_session(self, conn: sqlite3.Connection, user_id: str) -> str:
        raw_token = secrets.token_urlsafe(32)
        now = _utc_now()
        expires_at = now + timedelta(days=_SESSION_TTL_DAYS)
        conn.execute(
            """
            INSERT INTO auth_sessions (token_hash, user_id, created_at, expires_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                _hash_token(raw_token),
                user_id,
                now.isoformat(),
                expires_at.isoformat(),
            ),
        )
        return raw_token

    @staticmethod
    def _row_to_profile(row: sqlite3.Row) -> UserProfile:
        return UserProfile(
            user_id=row["user_id"],
            full_name=row["full_name"],
            email=row["email"],
            organization=row["organization"],
            created_at=row["created_at"],
        )

    def register_user(self, payload: SignUpRequest) -> AuthResponse:
        """Create a new user account and issue a session token."""
        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        created_at = _utc_now().isoformat()
        password_hash = _hash_password(payload.password)

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT user_id FROM users WHERE email = ?",
                (payload.email,),
            ).fetchone()
            if existing is not None:
                raise EmailAlreadyRegisteredError(
                    f"An account with email '{payload.email}' already exists."
                )

            conn.execute(
                """
                INSERT INTO users (user_id, full_name, email, organization, password_hash, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    payload.full_name,
                    payload.email,
                    payload.organization,
                    password_hash,
                    created_at,
                ),
            )
            token = self._create_session(conn, user_id)
            conn.commit()

        return AuthResponse(
            access_token=token,
            user=UserProfile(
                user_id=user_id,
                full_name=payload.full_name,
                email=payload.email,
                organization=payload.organization,
                created_at=created_at,
            ),
        )

    def authenticate_user(self, email: str, password: str) -> AuthResponse:
        """Validate email/password credentials and create a new session token."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
            if row is None or not _verify_password(password, row["password_hash"]):
                raise InvalidCredentialsError("Invalid email or password.")

            token = self._create_session(conn, row["user_id"])
            conn.commit()
            profile = self._row_to_profile(row)

        return AuthResponse(access_token=token, user=profile)

    def get_user_by_token(self, raw_token: str) -> Optional[UserProfile]:
        """Look up active, unexpired session and return the associated user profile."""
        if not raw_token or not raw_token.strip():
            return None

        token_hash = _hash_token(raw_token.strip())
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.*, s.expires_at
                FROM auth_sessions s
                JOIN users u ON u.user_id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if row is None:
                return None

            try:
                expires_at = datetime.fromisoformat(row["expires_at"])
            except ValueError:
                expires_at = _utc_now() - timedelta(seconds=1)

            if expires_at <= _utc_now():
                conn.execute("DELETE FROM auth_sessions WHERE token_hash = ?", (token_hash,))
                conn.commit()
                return None

            return self._row_to_profile(row)

    def revoke_token(self, raw_token: str) -> None:
        """Delete a session token if present."""
        if not raw_token or not raw_token.strip():
            return
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?",
                (_hash_token(raw_token.strip()),),
            )
            conn.commit()


@lru_cache(maxsize=1)
def get_auth_store() -> AuthStore:
    settings: Settings = get_settings()
    return AuthStore(db_path=settings.recommendations_db_file)
